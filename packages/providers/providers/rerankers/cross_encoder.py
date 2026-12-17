"""Local cross-encoder Reranker — independently swappable, not coupled to Ollama.

A cross-encoder scores (query, chunk) pairs jointly, which is more accurate
than the dense/sparse retrieval scores (computed independently per vector)
but too slow to run over the whole corpus — hence it only reranks the
top-N candidates hybrid search already narrowed down.
"""

from __future__ import annotations

from contracts import RetrievedChunk
from sentence_transformers import CrossEncoder

DEFAULT_MODEL_NAME = "cross-encoder/ms-marco-MiniLM-L-6-v2"


class CrossEncoderReranker:
    """Satisfies the Reranker Protocol via a local sentence-transformers model."""

    def __init__(self, model_name: str = DEFAULT_MODEL_NAME) -> None:
        self._model = CrossEncoder(model_name)

    def rerank(self, query: str, chunks: list[RetrievedChunk]) -> list[RetrievedChunk]:
        if not chunks:
            return []
        pairs = [(query, retrieved.chunk.text) for retrieved in chunks]
        scores = self._model.predict(pairs)
        rescored = [
            retrieved.model_copy(update={"rerank_score": float(score)})
            for retrieved, score in zip(chunks, scores, strict=True)
        ]
        return sorted(rescored, key=lambda retrieved: retrieved.rerank_score or 0.0, reverse=True)
