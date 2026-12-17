"""Proves pre-retrieval ACL filtering actually isolates roles in Qdrant.

Requires the infra/docker-compose.yml `qdrant` service running on
localhost:6333 (see docs/00-architecture.md §7). Uses the offline
(fastembed) embedding provider so no Ollama daemon is required — only
Docker. Run with: `uv run pytest -m integration`.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime

import pytest
import pytest_asyncio
from contracts import AccessContext, DocumentRecord
from ingestion_governance.chunkers import FixedSizeChunker
from providers import FastEmbedEmbeddingProvider, QdrantVectorStore
from qdrant_client import AsyncQdrantClient

pytestmark = pytest.mark.integration


@dataclass
class SeededStore:
    store: QdrantVectorStore
    embedding_provider: FastEmbedEmbeddingProvider

    async def search_as(self, role: str) -> set[str]:
        query_vector = (await self.embedding_provider.embed(["company policy question"]))[0]
        access = AccessContext(user_id="test-user", role=role)  # type: ignore[arg-type]
        results = await self.store.search(query_vector, access, top_k=10)
        return {result.chunk.doc_id for result in results}


def _document(doc_id: str, roles: list[str]) -> DocumentRecord:
    return DocumentRecord(
        doc_id=doc_id,
        source_path=f"{doc_id}.md",
        content_hash=doc_id,
        acl_roles=roles,  # type: ignore[arg-type]
        status="active",
        updated_at=datetime(2026, 1, 1, tzinfo=UTC),
    )


@pytest_asyncio.fixture
async def seeded_store() -> AsyncIterator[SeededStore]:
    provider = FastEmbedEmbeddingProvider()
    client = AsyncQdrantClient(url="http://localhost:6333")
    collection = f"test_acl_isolation_{uuid.uuid4().hex[:8]}"
    store = QdrantVectorStore(client, collection_name=collection, vector_size=provider.dimension)
    chunker = FixedSizeChunker(chunk_size_tokens=50, overlap_tokens=0)

    seed_docs = [
        (_document("pub-doc", ["public"]), "Public holidays are listed on the company calendar."),
        (
            _document("fin-doc", ["finance"]),
            "Expense approvals over $500 require Finance Director sign-off, per POL-FIN-409.",
        ),
        (
            _document("eng-doc", ["engineering"]),
            "VPN handshake failures surface as error code ERR-VPN-712.",
        ),
    ]
    for document, text in seed_docs:
        chunks = chunker.chunk(document, text)
        vectors = await provider.embed([chunk.text for chunk in chunks])
        await store.upsert(chunks, vectors)

    try:
        yield SeededStore(store=store, embedding_provider=provider)
    finally:
        await client.delete_collection(collection)
        await client.close()


async def test_finance_role_sees_public_and_finance_but_not_engineering(
    seeded_store: SeededStore,
) -> None:
    assert await seeded_store.search_as("finance") == {"pub-doc", "fin-doc"}


async def test_engineering_role_sees_public_and_engineering_but_not_finance(
    seeded_store: SeededStore,
) -> None:
    assert await seeded_store.search_as("engineering") == {"pub-doc", "eng-doc"}


async def test_public_role_sees_only_public_doc(seeded_store: SeededStore) -> None:
    assert await seeded_store.search_as("public") == {"pub-doc"}
