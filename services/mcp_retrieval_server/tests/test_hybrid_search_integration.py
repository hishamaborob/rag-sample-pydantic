"""Proves hybrid dense+sparse search + ACL filtering + reranking compose
correctly against a real Qdrant — not just that each piece works alone.

Requires infra/docker-compose.yml's `qdrant` service running on
localhost:6333. Uses the offline (fastembed) embedding providers and the
real local cross-encoder, so no Ollama daemon is required — only Docker.
Run with: `uv run pytest -m integration`.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime

import pytest
import pytest_asyncio
from contracts import AccessContext, ChunkRecord, DocumentRecord
from mcp_retrieval_server.retrieval.hybrid_search import HybridSearchEngine
from providers import (
    CrossEncoderReranker,
    FastEmbedEmbeddingProvider,
    FastEmbedSparseEmbeddingProvider,
    QdrantVectorStore,
    Settings,
)
from qdrant_client import AsyncQdrantClient

pytestmark = pytest.mark.integration


def _document(doc_id: str, roles: list[str]) -> DocumentRecord:
    return DocumentRecord(
        doc_id=doc_id,
        source_path=f"{doc_id}.md",
        content_hash=doc_id,
        acl_roles=roles,  # type: ignore[arg-type]
        status="active",
        updated_at=datetime(2026, 1, 1, tzinfo=UTC),
    )


def _chunk(document: DocumentRecord, text: str) -> ChunkRecord:
    return ChunkRecord(
        chunk_id=f"{document.doc_id}-0",
        doc_id=document.doc_id,
        text=text,
        chunk_strategy="fixed",
        acl_roles=document.acl_roles,
        token_count=len(text.split()),
    )


@pytest_asyncio.fixture
async def seeded_engine() -> AsyncIterator[HybridSearchEngine]:
    dense = FastEmbedEmbeddingProvider()
    sparse = FastEmbedSparseEmbeddingProvider()
    client = AsyncQdrantClient(url="http://localhost:6333")
    collection = f"test_hybrid_search_{uuid.uuid4().hex[:8]}"
    store = QdrantVectorStore(client, collection_name=collection, vector_size=dense.dimension)

    seed_docs = [
        (_document("fin-doc", ["finance"]), "The office has free coffee and snacks every day."),
        (
            _document("eng-doc", ["engineering"]),
            "VPN handshake failures surface as error code ERR-VPN-712 in the client log.",
        ),
        (_document("eng-doc-2", ["engineering"]), "Deployment approvals require one reviewer."),
    ]
    for document, text in seed_docs:
        chunk = _chunk(document, text)
        dense_vector = (await dense.embed([chunk.text]))[0]
        sparse_vector = (await sparse.embed_documents([chunk.text]))[0]
        await store.upsert([chunk], [dense_vector], [sparse_vector])

    engine = HybridSearchEngine(
        vector_store=store,
        embedding_provider=dense,
        sparse_embedding_provider=sparse,
        reranker=CrossEncoderReranker(Settings(_env_file=None).reranker_model),
    )
    try:
        yield engine
    finally:
        await client.delete_collection(collection)
        await client.close()


async def test_hybrid_search_surfaces_exact_error_code_chunk_top_of_rerank(
    seeded_engine: HybridSearchEngine,
) -> None:
    access = AccessContext(user_id="u1", role="engineering")
    results = await seeded_engine.search(
        ["What error code appears for a VPN handshake failure?"], access, top_k=3, use_hybrid=True
    )

    assert results, "expected at least one result"
    assert "ERR-VPN-712" in results[0].chunk.text
    assert results[0].rerank_score is not None


async def test_hybrid_search_still_enforces_acl_isolation(
    seeded_engine: HybridSearchEngine,
) -> None:
    finance_access = AccessContext(user_id="u1", role="finance")
    results = await seeded_engine.search(
        ["What error code appears for a VPN handshake failure?"],
        finance_access,
        top_k=10,
        use_hybrid=True,
    )
    assert all(r.chunk.doc_id != "eng-doc" for r in results)


async def test_merging_multiple_sub_queries_covers_both_documents(
    seeded_engine: HybridSearchEngine,
) -> None:
    access = AccessContext(user_id="u1", role="engineering")
    results = await seeded_engine.search(
        ["VPN handshake error code", "deployment approval requirements"],
        access,
        top_k=10,
        use_hybrid=True,
    )
    doc_ids = {r.chunk.doc_id for r in results}
    assert doc_ids == {"eng-doc", "eng-doc-2"}
