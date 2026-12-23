"""The PydanticAI orchestrator agent — the Stage 2 centerpiece of rag_api.

The agent's only tool is `search_knowledge_base`, backed by a
`RetrievalClient` (real MCP calls in production, a fake in tests) — the
agent decides when and how many times to call it, same as any PydanticAI
tool-calling loop. Citations are never parsed out of the model's answer
text: they're built programmatically from whatever chunks the tool calls
actually retrieved, via `get_document_metadata` for the real `source_path`.
This keeps citations trustworthy even if the model's wording drifts.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field

from contracts import (
    AccessContext,
    Citation,
    Prompt,
    PromptProvider,
    RAGAnswer,
    RetrievalClient,
    RetrievalRequest,
    RetrievedChunk,
)
from opentelemetry import trace
from opentelemetry.context import Context
from opentelemetry.trace import StatusCode
from pydantic import BaseModel
from pydantic_ai import Agent, RunContext, UnexpectedModelBehavior
from pydantic_ai.models import Model

from .guardrails.input_guardrails import check_prompt_injection
from .guardrails.output_guardrails import filter_acl_violations
from .metrics import (
    E2E_LATENCY_SECONDS,
    GENERATION_FAILURES_TOTAL,
    GUARDRAIL_BLOCKS_TOTAL,
    STAGE_LATENCY_SECONDS,
)

_tracer = trace.get_tracer(__name__)

# Not a security guardrail like the input/output ones — an outcome flag for
# when the model's final response never validated against AgentAnswer even
# after PydanticAI's retries, so answer_question degrades to a canned
# fallback instead of letting the request crash with a 500 (see
# answer_question's except UnexpectedModelBehavior clause).
GENERATION_FAILED_FLAG = "generation_validation_failed"

SYSTEM_PROMPT = Prompt(
    name="rag-orchestrator-system",
    text="You are AcmeCorp's internal knowledge assistant. Always call the "
    "search_knowledge_base tool at least once before answering — never "
    "answer from memory. Answer only using the retrieved passages; if "
    "nothing relevant comes back, say plainly that you don't have that "
    "information rather than guessing. Your response must always be a JSON "
    "object with exactly one field named 'answer' holding your reply as a "
    "string — including when you don't have the information, in which case "
    "set 'answer' to a plain sentence saying so. Never respond with any "
    "other field name (for example, never use an 'error' field).",
)


class AgentAnswer(BaseModel):
    answer: str


@dataclass
class AgentDeps:
    access: AccessContext
    retrieval_client: RetrievalClient
    top_k: int
    retrieved_chunks: list[RetrievedChunk] = field(default_factory=list)
    # Accumulated across every search_knowledge_base tool call the agent
    # makes during one agent.run() — lets answer_question isolate "time
    # spent retrieving" from "time spent generating" despite both happening
    # inside the single agent.run() black box (see answer_question).
    retrieval_ms_total: float = 0.0


def build_orchestrator_agent(
    model: Model, prompts: PromptProvider, *, output_retries: int
) -> Agent[AgentDeps, AgentAnswer]:
    agent: Agent[AgentDeps, AgentAnswer] = Agent(
        model,
        deps_type=AgentDeps,
        output_type=AgentAnswer,
        # PydanticAI's own default is 1 retry; a real model occasionally needs a second nudge
        # (see the except UnexpectedModelBehavior clause below for what
        # happens if it still doesn't comply after that).
        retries={"output": output_retries},
    )

    @agent.system_prompt
    def system_prompt() -> str:
        return prompts.get(SYSTEM_PROMPT)

    @agent.tool
    async def search_knowledge_base(ctx: RunContext[AgentDeps], query: str) -> str:
        """Search the internal AcmeCorp knowledge base for passages relevant to `query`."""
        request = RetrievalRequest(query=query, access=ctx.deps.access, top_k=ctx.deps.top_k)
        start = time.perf_counter()
        results = await ctx.deps.retrieval_client.search_knowledge_base(request)
        ctx.deps.retrieval_ms_total += (time.perf_counter() - start) * 1000
        ctx.deps.retrieved_chunks.extend(results)
        if not results:
            return "No relevant passages found."
        return "\n\n".join(f"[{i + 1}] {r.chunk.text}" for i, r in enumerate(results))

    return agent


async def _build_citations(
    retrieval_client: RetrievalClient, chunks: list[RetrievedChunk], max_citations: int
) -> list[Citation]:
    citations: list[Citation] = []
    seen_chunk_ids: set[str] = set()
    source_path_cache: dict[str, str] = {}

    for retrieved in chunks:
        if retrieved.chunk.chunk_id in seen_chunk_ids or len(citations) >= max_citations:
            continue
        seen_chunk_ids.add(retrieved.chunk.chunk_id)

        doc_id = retrieved.chunk.doc_id
        if doc_id not in source_path_cache:
            document = await retrieval_client.get_document_metadata(doc_id)
            source_path_cache[doc_id] = document.source_path if document else doc_id

        citations.append(
            Citation(
                doc_id=doc_id,
                chunk_id=retrieved.chunk.chunk_id,
                source_path=source_path_cache[doc_id],
                snippet=retrieved.chunk.text[:240],
            )
        )
    return citations


def _observe_stage(stage: str, elapsed_ms: float) -> None:
    STAGE_LATENCY_SECONDS.labels(stage=stage).observe(elapsed_ms / 1000)


async def answer_question(
    agent: Agent[AgentDeps, AgentAnswer],
    query: str,
    access: AccessContext,
    retrieval_client: RetrievalClient,
    *,
    top_k: int,
    max_citations: int,
    trace_content: bool = False,
) -> RAGAnswer:
    """Answers one question inside its own trace. When tracing is on, the
    answer_id *is* the trace ID, so an answer, its feedback and its eval scores
    all lead to the same trace."""
    # An empty Context makes this a new trace even if the caller has a span open.
    with _tracer.start_as_current_span("rag_query", context=Context()) as span:
        span_context = span.get_span_context()
        answer_id = (
            trace.format_trace_id(span_context.trace_id)
            if span_context.is_valid
            else uuid.uuid4().hex
        )
        span.set_attributes({"user.id": access.user_id, "role": access.role})
        if trace_content:
            span.set_attribute("langfuse.observation.input", query)

        answer = await _answer(
            agent,
            query,
            access,
            retrieval_client,
            answer_id=answer_id,
            top_k=top_k,
            max_citations=max_citations,
        )

        if answer.guardrail_flags:
            span.set_attribute("guardrail_flags", answer.guardrail_flags)
        if GENERATION_FAILED_FLAG in answer.guardrail_flags:
            span.set_status(StatusCode.ERROR, GENERATION_FAILED_FLAG)
        if trace_content:
            span.set_attribute("langfuse.observation.output", answer.answer)
        return answer


async def _answer(
    agent: Agent[AgentDeps, AgentAnswer],
    query: str,
    access: AccessContext,
    retrieval_client: RetrievalClient,
    *,
    answer_id: str,
    top_k: int,
    max_citations: int,
) -> RAGAnswer:
    total_start = time.perf_counter()

    input_guardrail_start = time.perf_counter()
    with _tracer.start_as_current_span("input_guardrail"):
        injection_flag = check_prompt_injection(query)
    input_guardrail_ms = (time.perf_counter() - input_guardrail_start) * 1000
    if injection_flag is not None:
        # Short-circuits before the agent/LLM is ever invoked — the point
        # of an input guardrail is to keep the suspect text away from the
        # model entirely, not just flag it after the fact.
        GUARDRAIL_BLOCKS_TOTAL.labels(guardrail="input").inc()
        total_ms = (time.perf_counter() - total_start) * 1000
        _observe_stage("input_guardrail", input_guardrail_ms)
        E2E_LATENCY_SECONDS.observe(total_ms / 1000)
        return RAGAnswer(
            answer_id=answer_id,
            answer="I can't process that request.",
            citations=[],
            guardrail_flags=[injection_flag],
            latency_ms={
                "input_guardrail_ms": round(input_guardrail_ms, 2),
                "total_ms": round(total_ms, 2),
            },
        )

    deps = AgentDeps(access=access, retrieval_client=retrieval_client, top_k=top_k)

    agent_start = time.perf_counter()
    try:
        result = await agent.run(query, deps=deps)
    except UnexpectedModelBehavior:
        # The model's final response never validated against AgentAnswer
        # even after the extra retry budget above — e.g. a real qwen3:8b
        # response shaped like {"error": "..."} instead of {"answer": "..."}
        # when it couldn't find relevant information. Degrade to a canned
        # answer rather than letting this surface as an unhandled 500 to
        # the caller (and to services/eval_runner, which would otherwise
        # record it as a generation_error rather than a scored, if weak,
        # answer).
        agent_run_ms = (time.perf_counter() - agent_start) * 1000
        total_ms = (time.perf_counter() - total_start) * 1000
        GENERATION_FAILURES_TOTAL.inc()
        _observe_stage("input_guardrail", input_guardrail_ms)
        _observe_stage("retrieval", deps.retrieval_ms_total)
        E2E_LATENCY_SECONDS.observe(total_ms / 1000)
        return RAGAnswer(
            answer_id=answer_id,
            answer=(
                "I wasn't able to generate a well-formed answer for that question. "
                "Please try rephrasing it."
            ),
            citations=[],
            guardrail_flags=[GENERATION_FAILED_FLAG],
            latency_ms={
                "input_guardrail_ms": round(input_guardrail_ms, 2),
                "retrieval_ms": round(deps.retrieval_ms_total, 2),
                "agent_run_ms": round(agent_run_ms, 2),
                "total_ms": round(total_ms, 2),
            },
        )
    agent_run_ms = (time.perf_counter() - agent_start) * 1000

    # The agent's tool-calling loop interleaves LLM generation and retrieval
    # tool calls inside one opaque agent.run() — retrieval_ms_total is the
    # only piece we can isolate directly (summed across every tool call);
    # generation_ms is what's left over, so it's an approximation that also
    # includes PydanticAI's own loop/parsing overhead, not pure LLM time.
    retrieval_ms = deps.retrieval_ms_total
    generation_ms = max(agent_run_ms - retrieval_ms, 0.0)

    output_guardrail_start = time.perf_counter()
    guardrail_flags: list[str] = []
    with _tracer.start_as_current_span("output_guardrail"):
        safe_chunks, acl_flag = filter_acl_violations(access, deps.retrieved_chunks)
    output_guardrail_ms = (time.perf_counter() - output_guardrail_start) * 1000
    if acl_flag is not None:
        guardrail_flags.append(acl_flag)
        GUARDRAIL_BLOCKS_TOTAL.labels(guardrail="output").inc()

    citation_start = time.perf_counter()
    with _tracer.start_as_current_span("citation_build"):
        citations = await _build_citations(retrieval_client, safe_chunks, max_citations)
    citation_build_ms = (time.perf_counter() - citation_start) * 1000

    total_ms = (time.perf_counter() - total_start) * 1000

    _observe_stage("input_guardrail", input_guardrail_ms)
    _observe_stage("retrieval", retrieval_ms)
    _observe_stage("generation", generation_ms)
    _observe_stage("output_guardrail", output_guardrail_ms)
    _observe_stage("citation_build", citation_build_ms)
    E2E_LATENCY_SECONDS.observe(total_ms / 1000)

    return RAGAnswer(
        answer_id=answer_id,
        answer=result.output.answer,
        citations=citations,
        guardrail_flags=guardrail_flags,
        latency_ms={
            "input_guardrail_ms": round(input_guardrail_ms, 2),
            "retrieval_ms": round(retrieval_ms, 2),
            "generation_ms": round(generation_ms, 2),
            "agent_run_ms": round(agent_run_ms, 2),
            "output_guardrail_ms": round(output_guardrail_ms, 2),
            "citation_build_ms": round(citation_build_ms, 2),
            "total_ms": round(total_ms, 2),
        },
    )
