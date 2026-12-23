"""Orchestrates the eval harness.

Retrieval metrics (Recall@K, MRR) always run, via a direct `RetrievalClient`
— the same real `search_knowledge_base` tool rag_api's agent calls, given
the golden case's actual question (no TestModel-dummy-argument detour,
since this talks to mcp_retrieval_server directly rather than through an
LLM-driven tool call).

RAG Triad scores (Context Relevance, Faithfulness, Answer Relevance) are
optional: they require a generated answer, fetched from a *running*
rag_api over HTTP (`POST /query`). If rag_api isn't reachable, or the
judge agents weren't supplied, generation scoring is skipped per-case
rather than failing the whole run — retrieval metrics are still useful on
their own.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import httpx
from contracts import AccessContext, EvalCase, RetrievalClient, RetrievalRequest
from opentelemetry import trace
from opentelemetry.context import Context
from pydantic_ai import Agent

from .metrics import mean, recall_at_k, reciprocal_rank
from .rag_triad import Score, score_answer_relevance, score_context_relevance, score_faithfulness

EVAL_USER_ID = "eval-runner"

_tracer = trace.get_tracer(__name__)


@dataclass
class CaseResult:
    case_id: str
    recall_at_k: float
    reciprocal_rank: float
    context_relevance: Score | None = None
    faithfulness: Score | None = None
    answer_relevance: Score | None = None
    generation_error: str | None = None
    # The Langfuse trace this case's scores belong to: the answer's if there is
    # one, otherwise the case's own. None when tracing is off.
    trace_id: str | None = None


@dataclass
class EvalReport:
    case_results: list[CaseResult] = field(default_factory=list)

    @property
    def mean_recall_at_k(self) -> float | None:
        return mean([r.recall_at_k for r in self.case_results])

    @property
    def mean_reciprocal_rank(self) -> float | None:
        return mean([r.reciprocal_rank for r in self.case_results])

    @property
    def mean_context_relevance(self) -> float | None:
        return mean([r.context_relevance.score for r in self.case_results if r.context_relevance])

    @property
    def mean_faithfulness(self) -> float | None:
        return mean([r.faithfulness.score for r in self.case_results if r.faithfulness])

    @property
    def mean_answer_relevance(self) -> float | None:
        return mean([r.answer_relevance.score for r in self.case_results if r.answer_relevance])


@dataclass
class EvalRunner:
    retrieval_client: RetrievalClient
    top_k: int = 10
    http_client: httpx.AsyncClient | None = None
    context_relevance_agent: Agent[None, Score] | None = None
    faithfulness_agent: Agent[None, Score] | None = None
    answer_relevance_agent: Agent[None, Score] | None = None
    trace_content: bool = False

    async def run(self, cases: list[EvalCase]) -> EvalReport:
        return EvalReport(case_results=[await self.run_case(case) for case in cases])

    async def run_case(self, case: EvalCase) -> CaseResult:
        with _tracer.start_as_current_span("eval_case", context=Context()) as span:
            span.set_attributes({"case_id": case.case_id, "role": case.role})
            if self.trace_content:
                span.set_attribute("langfuse.observation.input", case.question)
            result = await self._run_case(case)
            span_context = span.get_span_context()
            if result.trace_id is not None:
                span.set_attribute("answer_id", result.trace_id)
            elif span_context.is_valid:
                result.trace_id = trace.format_trace_id(span_context.trace_id)
            return result

    async def _run_case(self, case: EvalCase) -> CaseResult:
        access = AccessContext(user_id=EVAL_USER_ID, role=case.role)
        request = RetrievalRequest(query=case.question, access=access, top_k=self.top_k)
        retrieved = await self.retrieval_client.search_knowledge_base(request)
        retrieved_ids = [r.chunk.chunk_id for r in retrieved]

        result = CaseResult(
            case_id=case.case_id,
            recall_at_k=recall_at_k(retrieved_ids, case.expected_chunk_ids),
            reciprocal_rank=reciprocal_rank(retrieved_ids, case.expected_chunk_ids),
        )

        if self.http_client is None or self.context_relevance_agent is None:
            return result

        try:
            response = await self.http_client.post(
                "/query",
                json={
                    "query": case.question,
                    "user_id": EVAL_USER_ID,
                    "role": case.role,
                    "top_k": self.top_k,
                },
            )
            response.raise_for_status()
            payload = response.json()
        except httpx.HTTPError as exc:
            result.generation_error = str(exc)
            return result

        context_text = (
            "\n\n".join(c["snippet"] for c in payload["citations"]) or "(no citations retrieved)"
        )
        answer_text = payload["answer"]
        result.trace_id = payload["answer_id"]

        assert self.faithfulness_agent is not None
        assert self.answer_relevance_agent is not None
        result.context_relevance = await score_context_relevance(
            self.context_relevance_agent, case.question, context_text
        )
        result.faithfulness = await score_faithfulness(
            self.faithfulness_agent, context_text, answer_text
        )
        result.answer_relevance = await score_answer_relevance(
            self.answer_relevance_agent, case.question, answer_text
        )
        return result
