"""Swappable model-provider interfaces.

Concrete adapters (Ollama, a deterministic mock, a local sentence-transformers
cross-encoder, ...) implement these Protocols. Downstream code must depend
only on the Protocol, never import a concrete adapter directly — that's what
keeps Ollama optional and tests runnable without a daemon.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from .models import RetrievedChunk


@runtime_checkable
class LLMProvider(Protocol):
    """Chat/completion backend used by query rewriting and answer generation."""

    async def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        output_type: type | None = None,
    ) -> str: ...


@runtime_checkable
class EmbeddingProvider(Protocol):
    """Text -> dense vector backend used for both ingestion and query time."""

    @property
    def dimension(self) -> int: ...

    async def embed(self, texts: list[str]) -> list[list[float]]: ...


@runtime_checkable
class Reranker(Protocol):
    """Cross-encoder (or other) reranker applied after hybrid retrieval."""

    def rerank(self, query: str, chunks: list[RetrievedChunk]) -> list[RetrievedChunk]: ...
