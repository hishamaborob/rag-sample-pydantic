"""Runs one or more sub-queries against the VectorStore and merges the results.

Depends only on `contracts` Protocols (EmbeddingProvider,
SparseEmbeddingProvider, VectorStore, Reranker) — server.py is the only
module that wires in concrete Ollama/fastembed/Qdrant/cross-encoder
adapters.
"""

from __future__ import annotations

from dataclasses import dataclass

from contracts import (
    AccessContext,
    EmbeddingProvider,
    Reranker,
    RetrievedChunk,
    SparseEmbeddingProvider,
    VectorStore,
)
from opentelemetry import trace

_tracer = trace.get_tracer(__name__)

# Each sub-query over-fetches so that merging across sub-queries and then
# reranking still has enough candidates to work with before truncating to top_k.
_PER_QUERY_FETCH_MULTIPLIER = 2


@dataclass
class HybridSearchEngine:
    vector_store: VectorStore
    embedding_provider: EmbeddingProvider
    sparse_embedding_provider: SparseEmbeddingProvider
    reranker: Reranker | None = None

    async def search(
        self,
        sub_queries: list[str],
        access: AccessContext,
        top_k: int,
        use_hybrid: bool,
    ) -> list[RetrievedChunk]:
        by_chunk_id: dict[str, RetrievedChunk] = {}
        fetch_limit = top_k * _PER_QUERY_FETCH_MULTIPLIER

        with _tracer.start_as_current_span("retrieval") as span:
            for sub_query in sub_queries:
                dense_vector = (await self.embedding_provider.embed([sub_query]))[0]
                sparse_vector = (
                    await self.sparse_embedding_provider.embed_query(sub_query)
                    if use_hybrid
                    else None
                )
                results = await self.vector_store.search(
                    dense_vector, access, fetch_limit, sparse_vector=sparse_vector
                )
                for result in results:
                    existing = by_chunk_id.get(result.chunk.chunk_id)
                    if existing is None or result.dense_score > existing.dense_score:
                        by_chunk_id[result.chunk.chunk_id] = result
            span.set_attributes({"sub_queries": len(sub_queries), "candidates": len(by_chunk_id)})

        merged = list(by_chunk_id.values())
        if self.reranker is not None and merged:
            # Rerank against the primary (first / original) query — sub-queries
            # exist to widen recall, not to each get their own relevance ranking.
            with _tracer.start_as_current_span("rerank", attributes={"candidates": len(merged)}):
                merged = self.reranker.rerank(sub_queries[0], merged)
        else:
            merged.sort(key=lambda r: r.dense_score, reverse=True)
        return merged[:top_k]
