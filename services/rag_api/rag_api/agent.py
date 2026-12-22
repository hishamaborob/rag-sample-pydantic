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
from dataclasses import dataclass, field

from contracts import (
    AccessContext,
    Citation,
    RAGAnswer,
    RetrievalClient,
    RetrievalRequest,
    RetrievedChunk,
)
from pydantic import BaseModel
from pydantic_ai import Agent, RunContext
from pydantic_ai.models import Model

from .guardrails.input_guardrails import check_prompt_injection
from .guardrails.output_guardrails import filter_acl_violations

MAX_CITATIONS = 5
RETRIEVAL_TOP_K = 5

_SYSTEM_PROMPT = (
    "You are AcmeCorp's internal knowledge assistant. Always call the "
    "search_knowledge_base tool at least once before answering — never "
    "answer from memory. Answer only using the retrieved passages; if "
    "nothing relevant comes back, say plainly that you don't have that "
    "information rather than guessing."
)


class AgentAnswer(BaseModel):
    answer: str


@dataclass
class AgentDeps:
    access: AccessContext
    retrieval_client: RetrievalClient
    retrieved_chunks: list[RetrievedChunk] = field(default_factory=list)


def build_orchestrator_agent(model: Model) -> Agent[AgentDeps, AgentAnswer]:
    agent: Agent[AgentDeps, AgentAnswer] = Agent(
        model, deps_type=AgentDeps, output_type=AgentAnswer, system_prompt=_SYSTEM_PROMPT
    )

    @agent.tool
    async def search_knowledge_base(ctx: RunContext[AgentDeps], query: str) -> str:
        """Search the internal AcmeCorp knowledge base for passages relevant to `query`."""
        request = RetrievalRequest(query=query, access=ctx.deps.access, top_k=RETRIEVAL_TOP_K)
        results = await ctx.deps.retrieval_client.search_knowledge_base(request)
        ctx.deps.retrieved_chunks.extend(results)
        if not results:
            return "No relevant passages found."
        return "\n\n".join(f"[{i + 1}] {r.chunk.text}" for i, r in enumerate(results))

    return agent


async def _build_citations(
    retrieval_client: RetrievalClient, chunks: list[RetrievedChunk]
) -> list[Citation]:
    citations: list[Citation] = []
    seen_chunk_ids: set[str] = set()
    source_path_cache: dict[str, str] = {}

    for retrieved in chunks:
        if retrieved.chunk.chunk_id in seen_chunk_ids or len(citations) >= MAX_CITATIONS:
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


async def answer_question(
    agent: Agent[AgentDeps, AgentAnswer],
    query: str,
    access: AccessContext,
    retrieval_client: RetrievalClient,
) -> RAGAnswer:
    injection_flag = check_prompt_injection(query)
    if injection_flag is not None:
        # Short-circuits before the agent/LLM is ever invoked — the point
        # of an input guardrail is to keep the suspect text away from the
        # model entirely, not just flag it after the fact.
        return RAGAnswer(
            answer="I can't process that request.",
            citations=[],
            guardrail_flags=[injection_flag],
        )

    deps = AgentDeps(access=access, retrieval_client=retrieval_client)

    start = time.perf_counter()
    result = await agent.run(query, deps=deps)
    elapsed_ms = (time.perf_counter() - start) * 1000

    guardrail_flags: list[str] = []
    safe_chunks, acl_flag = filter_acl_violations(access, deps.retrieved_chunks)
    if acl_flag is not None:
        guardrail_flags.append(acl_flag)

    citations = await _build_citations(retrieval_client, safe_chunks)
    return RAGAnswer(
        answer=result.output.answer,
        citations=citations,
        guardrail_flags=guardrail_flags,
        latency_ms={"agent_run_ms": round(elapsed_ms, 2)},
    )
