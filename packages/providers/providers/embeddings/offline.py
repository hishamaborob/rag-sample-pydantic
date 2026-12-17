"""Offline EmbeddingProvider — no network, no Ollama daemon required.

Used as the default for tests/CI and as a demo fallback. Backed by
`fastembed`, which runs a small ONNX model on CPU (no torch dependency).
The model is downloaded once and cached locally.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from fastembed import TextEmbedding

DEFAULT_MODEL_NAME = "BAAI/bge-small-en-v1.5"
DEFAULT_CACHE_DIR = Path.home() / ".cache" / "rag_sample" / "fastembed"


class FastEmbedEmbeddingProvider:
    """Local sentence-embedding model satisfying the EmbeddingProvider Protocol."""

    def __init__(
        self, model_name: str = DEFAULT_MODEL_NAME, cache_dir: Path = DEFAULT_CACHE_DIR
    ) -> None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        self._model = TextEmbedding(model_name=model_name, cache_dir=str(cache_dir))
        self._dimension = len(next(iter(self._model.embed(["dimension probe"]))))

    @property
    def dimension(self) -> int:
        return self._dimension

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return await asyncio.to_thread(self._embed_sync, texts)

    def _embed_sync(self, texts: list[str]) -> list[list[float]]:
        return [vector.tolist() for vector in self._model.embed(texts)]
