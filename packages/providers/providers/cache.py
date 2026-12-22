"""In-memory TTL+LRU cache satisfying `contracts.RetrievalCache`.

Good enough for a single-process local demo; swap in a Redis-backed
implementation behind the same Protocol for a multi-process deployment
without touching `rag_api.caching.CachingRetrievalClient`, which only
depends on the Protocol.
"""

from __future__ import annotations

import time
from collections import OrderedDict

from contracts import RetrievedChunk

DEFAULT_TTL_SECONDS = 300.0
DEFAULT_MAX_SIZE = 256


class InMemoryTTLCache:
    def __init__(
        self, ttl_seconds: float = DEFAULT_TTL_SECONDS, max_size: int = DEFAULT_MAX_SIZE
    ) -> None:
        self._ttl = ttl_seconds
        self._max_size = max_size
        self._store: OrderedDict[str, tuple[float, list[RetrievedChunk]]] = OrderedDict()

    async def get(self, key: str) -> list[RetrievedChunk] | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if time.monotonic() >= expires_at:
            del self._store[key]
            return None
        self._store.move_to_end(key)
        return value

    async def set(self, key: str, value: list[RetrievedChunk]) -> None:
        if key in self._store:
            del self._store[key]
        elif len(self._store) >= self._max_size:
            self._store.popitem(last=False)  # evict least-recently-used
        self._store[key] = (time.monotonic() + self._ttl, value)
