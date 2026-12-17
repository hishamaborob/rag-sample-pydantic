"""Ollama-backed EmbeddingProvider — the normal local-development path.

The embedding dimension depends on the model, so it's determined once with a
synchronous probe call at construction time (requires the daemon to be
reachable when this adapter is actually used, not just imported).
"""

from __future__ import annotations

import httpx

DEFAULT_BASE_URL = "http://localhost:11434"
DEFAULT_MODEL = "embeddinggemma"


class OllamaEmbeddingProvider:
    """Calls Ollama's `/api/embed` endpoint; satisfies the EmbeddingProvider Protocol."""

    def __init__(self, base_url: str = DEFAULT_BASE_URL, model: str = DEFAULT_MODEL) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._dimension = len(self._embed_sync(["dimension probe"])[0])

    @property
    def dimension(self) -> int:
        return self._dimension

    async def embed(self, texts: list[str]) -> list[list[float]]:
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                f"{self._base_url}/api/embed",
                json={"model": self._model, "input": texts},
            )
            response.raise_for_status()
            return list(response.json()["embeddings"])

    def _embed_sync(self, texts: list[str]) -> list[list[float]]:
        with httpx.Client(timeout=60) as client:
            response = client.post(
                f"{self._base_url}/api/embed",
                json={"model": self._model, "input": texts},
            )
            response.raise_for_status()
            return list(response.json()["embeddings"])
