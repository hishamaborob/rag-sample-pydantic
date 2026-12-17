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

import os
import time
from dataclasses import dataclass, field

from contracts import AccessContext, Citation, RAGAnswer, RetrievalRequest, RetrievedChunk
from pydantic import BaseModel
from pydantic_ai import Agent, RunContext
from pydantic_ai.models import Model
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.models.test import TestModel
from pydantic_ai.providers.openai import OpenAIProvider

from .mcp_client import RetrievalClient

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434"
DEFAULT_OLLAMA_MODEL = "qwen3:8b"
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


def build_model(
    *,
    use_mock: bool = True,
    base_url: str = DEFAULT_OLLAMA_BASE_URL,
    model_name: str = DEFAULT_OLLAMA_MODEL,
) -> Model:
    if use_mock:
        return TestModel()
    return OpenAIChatModel(
        model_name, provider=OpenAIProvider(base_url=f"{base_url}/v1", api_key="ollama")
    )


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
    deps = AgentDeps(access=access, retrieval_client=retrieval_client)

    start = time.perf_counter()
    result = await agent.run(query, deps=deps)
    elapsed_ms = (time.perf_counter() - start) * 1000

    citations = await _build_citations(retrieval_client, deps.retrieved_chunks)
    return RAGAnswer(
        answer=result.output.answer,
        citations=citations,
        latency_ms={"agent_run_ms": round(elapsed_ms, 2)},
    )
