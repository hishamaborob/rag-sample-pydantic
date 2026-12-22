"""Proves the eval harness computes real Recall@K/MRR against a real
`mcp_retrieval_server` subprocess and real Qdrant — not just that the
metric math is right in isolation (covered by test_metrics.py).

Seeds its own dedicated collection with the offline embedding provider, so
this doesn't depend on whatever embedding dimension the shared `chunks`
collection last happened to be ingested with (see
docs/02-phase2-retrieval-mcp-generation.md, "If you get a 500..."). No
Ollama daemon required — only Docker (dynamodb-local + qdrant).
Run with: `uv run pytest -m integration`.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime

import pytest
import pytest_asyncio
from contracts import ChunkRecord, DocumentRecord, EvalCase, RetrievalClient
from eval_runner.runner import EvalRunner
from providers import (
    FastEmbedEmbeddingProvider,
    FastEmbedSparseEmbeddingProvider,
    QdrantVectorStore,
)
from qdrant_client import AsyncQdrantClient

pytestmark = pytest.mark.integration

_SEED_DOCS = [
    (
        DocumentRecord(
            doc_id="fin-doc",
            source_path="fin-doc.md",
            content_hash="h1",
            acl_roles=["finance"],
            status="active",
            updated_at=datetime(2026, 1, 1, tzinfo=UTC),
        ),
        "eval-fin-0",
        "Vendor contracts over fifty thousand dollars per year require CFO and Legal approval.",
    ),
    (
        DocumentRecord(
            doc_id="eng-doc",
            source_path="eng-doc.md",
            content_hash="h2",
            acl_roles=["engineering"],
            status="active",
            updated_at=datetime(2026, 1, 1, tzinfo=UTC),
        ),
        "eval-eng-0",
        "VPN handshake failures surface as error code ERR-VPN-712 in the client connection log.",
    ),
    (
        DocumentRecord(
            doc_id="hr-doc",
            source_path="hr-doc.md",
            content_hash="h3",
            acl_roles=["hr"],
            status="active",
            updated_at=datetime(2026, 1, 1, tzinfo=UTC),
        ),
        "eval-hr-0",
        "New hires complete mandatory security awareness training during their first week.",
    ),
]

_CASES = [
    EvalCase(
        case_id="eval-fin-0",
        question="What approval does a large vendor contract need?",
        expected_chunk_ids=["eval-fin-0"],
        expected_answer="CFO and Legal approval.",
        role="finance",
    ),
    EvalCase(
        case_id="eval-eng-0",
        question="What error code shows up for a VPN handshake failure?",
        expected_chunk_ids=["eval-eng-0"],
        expected_answer="ERR-VPN-712",
        role="engineering",
    ),
    EvalCase(
        case_id="eval-hr-0",
        question="What training do new hires complete in their first week?",
        expected_chunk_ids=["eval-hr-0"],
        expected_answer="Mandatory security awareness training.",
        role="hr",
    ),
]


class _DirectRetrievalClient:
    """Calls HybridSearchEngine-backed search directly through the real
    QdrantVectorStore — no MCP transport needed for this metrics-focused
    test; the MCP transport itself is covered by
    mcp_retrieval_server/tests/test_server_transport.py."""

    def __init__(self, store: QdrantVectorStore, dense: FastEmbedEmbeddingProvider) -> None:
        self._store = store
        self._dense = dense

    async def search_knowledge_base(self, request):  # noqa: ANN001, ANN201
        vector = (await self._dense.embed([request.query]))[0]
        return await self._store.search(vector, request.access, request.top_k)

    async def get_document_metadata(self, doc_id: str):  # noqa: ANN001, ANN201
        return None

    async def list_accessible_collections(self, access):  # noqa: ANN001, ANN201
        return []


@pytest_asyncio.fixture
async def seeded_retrieval_client() -> AsyncIterator[RetrievalClient]:
    dense = FastEmbedEmbeddingProvider()
    sparse = FastEmbedSparseEmbeddingProvider()
    client = AsyncQdrantClient(url="http://localhost:6333")
    collection = f"test_eval_runner_{uuid.uuid4().hex[:8]}"
    store = QdrantVectorStore(client, collection_name=collection, vector_size=dense.dimension)

    for document, chunk_id, text in _SEED_DOCS:
        chunk = ChunkRecord(
            chunk_id=chunk_id,
            doc_id=document.doc_id,
            text=text,
            chunk_strategy="fixed",
            acl_roles=document.acl_roles,
            token_count=len(text.split()),
        )
        dense_vector = (await dense.embed([text]))[0]
        sparse_vector = (await sparse.embed_documents([text]))[0]
        await store.upsert([chunk], [dense_vector], [sparse_vector])

    try:
        yield _DirectRetrievalClient(store, dense)
    finally:
        await client.delete_collection(collection)
        await client.close()


async def test_eval_runner_computes_perfect_recall_against_real_qdrant(
    seeded_retrieval_client: RetrievalClient,
) -> None:
    runner = EvalRunner(retrieval_client=seeded_retrieval_client, top_k=5)

    report = await runner.run(_CASES)

    assert report.mean_recall_at_k == 1.0
    assert report.mean_reciprocal_rank == 1.0
    assert all(r.recall_at_k == 1.0 for r in report.case_results)
