"""Caches full `search_knowledge_base` round trips in front of any
`RetrievalClient` — real MCP calls in production, fakes in tests.

A query-level cache (not an embedding-level one) is the deliberate choice
here: for a repeat question it skips the query-rewrite LLM call, every
sub-query embedding, the Qdrant hybrid search, and the reranker in one shot,
which is strictly more latency saved than caching embeddings alone would
buy. The trade-off is that only exact (normalized) repeats hit — a
paraphrase of the same question still does the full round trip, same as an
embedding-only cache would for a paraphrase with different wording. See
docs/03-phase3-eval-guardrails-observability.md for the full discussion.

This wraps the client at the rag_api layer (not inside mcp_retrieval_server)
specifically so cache hit/miss metrics land in the one process that exposes
`/metrics` to Prometheus.
"""

from __future__ import annotations

from contracts import AccessContext, DocumentRecord, RetrievalCache, RetrievalClient
from contracts.models import RetrievalRequest, RetrievedChunk
from opentelemetry import trace

from .metrics import CACHE_REQUESTS_TOTAL


def _cache_key(request: RetrievalRequest) -> str:
    normalized_query = " ".join(request.query.strip().lower().split())
    return f"{request.access.role}:{request.top_k}:{request.use_hybrid}:{normalized_query}"


class CachingRetrievalClient:
    """Satisfies `RetrievalClient` by caching `search_knowledge_base` only —
    `get_document_metadata`/`list_accessible_collections` are already cheap
    DynamoDB point lookups made at most once per unique doc_id per request
    (see `agent._build_citations`'s own per-request cache)."""

    def __init__(self, inner: RetrievalClient, cache: RetrievalCache) -> None:
        self._inner = inner
        self._cache = cache

    async def search_knowledge_base(self, request: RetrievalRequest) -> list[RetrievedChunk]:
        key = _cache_key(request)
        cached = await self._cache.get(key)
        # On a hit the trace has no MCP spans; this says why.
        trace.get_current_span().set_attribute("cache.hit", cached is not None)
        if cached is not None:
            CACHE_REQUESTS_TOTAL.labels(result="hit").inc()
            return cached

        CACHE_REQUESTS_TOTAL.labels(result="miss").inc()
        results = await self._inner.search_knowledge_base(request)
        await self._cache.set(key, results)
        return results

    async def get_document_metadata(self, doc_id: str) -> DocumentRecord | None:
        return await self._inner.get_document_metadata(doc_id)

    async def list_accessible_collections(self, access: AccessContext) -> list[str]:
        return await self._inner.list_accessible_collections(access)
