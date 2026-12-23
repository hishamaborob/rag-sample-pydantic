"""Swappable model-provider interfaces.

Concrete adapters (Ollama, a deterministic mock, a local sentence-transformers
cross-encoder, ...) implement these Protocols. Downstream code must depend
only on the Protocol, never import a concrete adapter directly — that's what
keeps Ollama optional and tests runnable without a daemon.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from .models import RetrievedChunk, SparseVector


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


@runtime_checkable
class SparseEmbeddingProvider(Protocol):
    """BM25-style sparse vector backend, for hybrid search alongside EmbeddingProvider.

    Document- and query-side embedding are asymmetric for BM25 (document
    vectors carry term-frequency weights; query vectors are 0/1 term
    presence), hence the two separate methods rather than one `embed()`.
    """

    async def embed_documents(self, texts: list[str]) -> list[SparseVector]: ...

    async def embed_query(self, text: str) -> SparseVector: ...


@dataclass(frozen=True)
class Prompt:
    """A named prompt. `text` ships with the code: it seeds the prompt store
    and is what runs whenever the store has no answer."""

    name: str
    text: str


@runtime_checkable
class PromptProvider(Protocol):
    """Resolves a Prompt to the text to use right now. Called once per agent
    run rather than at startup, so an edited prompt applies without a restart.

    Must not raise: a prompt store outage falls back to `prompt.text`.
    """

    def get(self, prompt: Prompt) -> str: ...
