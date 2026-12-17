"""Offline BM25-style SparseEmbeddingProvider, via fastembed's SparseTextEmbedding.

Same no-daemon philosophy as `offline.py`'s dense provider: a tiny local
model (`Qdrant/bm25`, ~10MB, no torch), cached locally after first download.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from contracts import SparseVector
from fastembed import SparseTextEmbedding

DEFAULT_MODEL_NAME = "Qdrant/bm25"
DEFAULT_CACHE_DIR = Path.home() / ".cache" / "rag_sample" / "fastembed"


class FastEmbedSparseEmbeddingProvider:
    """Local BM25 sparse embeddings satisfying the SparseEmbeddingProvider Protocol."""

    def __init__(
        self, model_name: str = DEFAULT_MODEL_NAME, cache_dir: Path = DEFAULT_CACHE_DIR
    ) -> None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        self._model = SparseTextEmbedding(model_name=model_name, cache_dir=str(cache_dir))

    async def embed_documents(self, texts: list[str]) -> list[SparseVector]:
        return await asyncio.to_thread(self._embed_documents_sync, texts)

    async def embed_query(self, text: str) -> SparseVector:
        vectors = await asyncio.to_thread(self._embed_query_sync, text)
        return vectors[0]

    def _embed_documents_sync(self, texts: list[str]) -> list[SparseVector]:
        return [
            SparseVector(indices=embedding.indices.tolist(), values=embedding.values.tolist())
            for embedding in self._model.embed(texts)
        ]

    def _embed_query_sync(self, text: str) -> list[SparseVector]:
        return [
            SparseVector(indices=embedding.indices.tolist(), values=embedding.values.tolist())
            for embedding in self._model.query_embed([text])
        ]
