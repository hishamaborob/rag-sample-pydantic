from __future__ import annotations

from contracts import ChunkRecord, RetrievalRequest, RetrievedChunk
from providers import InMemoryTTLCache
from rag_api.caching import CachingRetrievalClient

CHUNK = ChunkRecord(
    chunk_id="c0",
    doc_id="d0",
    text="some text",
    chunk_strategy="fixed",
    acl_roles=["engineering"],
    token_count=2,
)


def _request(query: str, role: str = "engineering") -> RetrievalRequest:
    return RetrievalRequest(query=query, access={"user_id": "u1", "role": role}, top_k=5)


async def test_identical_query_hits_cache_and_skips_inner_call(FakeRetrievalClient) -> None:
    inner = FakeRetrievalClient(search_results=[RetrievedChunk(chunk=CHUNK, dense_score=0.9)])
    client = CachingRetrievalClient(inner, InMemoryTTLCache(ttl_seconds=60.0, max_size=10))

    first = await client.search_knowledge_base(_request("What VPN error occurs?"))
    second = await client.search_knowledge_base(_request("  WHAT vpn error occurs?  "))

    assert first == second
    assert inner.search_call_count == 1  # normalized to the same cache key


async def test_different_query_misses_cache(FakeRetrievalClient) -> None:
    inner = FakeRetrievalClient(search_results=[RetrievedChunk(chunk=CHUNK, dense_score=0.9)])
    client = CachingRetrievalClient(inner, InMemoryTTLCache(ttl_seconds=60.0, max_size=10))

    await client.search_knowledge_base(_request("question one"))
    await client.search_knowledge_base(_request("question two"))

    assert inner.search_call_count == 2


async def test_same_query_different_role_misses_cache(FakeRetrievalClient) -> None:
    inner = FakeRetrievalClient(search_results=[RetrievedChunk(chunk=CHUNK, dense_score=0.9)])
    client = CachingRetrievalClient(inner, InMemoryTTLCache(ttl_seconds=60.0, max_size=10))

    await client.search_knowledge_base(_request("same question", role="engineering"))
    await client.search_knowledge_base(_request("same question", role="finance"))

    assert inner.search_call_count == 2  # ACL-sensitive: never share a cache entry across roles


async def test_ttl_cache_expires_immediately_with_non_positive_ttl() -> None:
    cache = InMemoryTTLCache(ttl_seconds=-1.0, max_size=10)
    await cache.set("k", [RetrievedChunk(chunk=CHUNK, dense_score=0.9)])

    assert await cache.get("k") is None


async def test_ttl_cache_evicts_least_recently_used_when_full() -> None:
    cache = InMemoryTTLCache(ttl_seconds=60.0, max_size=2)
    value = [RetrievedChunk(chunk=CHUNK, dense_score=0.9)]

    await cache.set("a", value)
    await cache.set("b", value)
    await cache.get("a")  # touch "a" so "b" becomes the least-recently-used
    await cache.set("c", value)  # evicts "b", not "a"

    assert await cache.get("a") is not None
    assert await cache.get("b") is None
    assert await cache.get("c") is not None
