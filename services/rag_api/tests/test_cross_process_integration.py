"""Proves rag_api and mcp_retrieval_server actually talk to each other as
two separate OS processes over real MCP stdio — not just that each one's
own unit tests pass in isolation.

Spawns `mcp_retrieval_server` for real (`uv run mcp-retrieval-server`) with
EMBEDDING_PROVIDER=offline and USE_MOCK_LLM=true so no Ollama daemon is
needed. Points it at a dedicated collection (QDRANT_COLLECTION) that this
test seeds itself, rather than depending on whatever embedding dimension
the shared `chunks` collection last happened to be ingested with — that
coupling is exactly the kind of fragility `QdrantVectorStore`'s dimension
check now catches loudly instead of silently misbehaving (see
docs/02-phase2-retrieval-mcp-generation.md, "If you get a 500...").
Requires infra/docker-compose.yml's dynamodb-local + qdrant running.
Run with: `uv run pytest -m integration`.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from contracts import AccessContext, ChunkRecord, DocumentRecord
from providers import (
    DynamoDbDocumentRepository,
    FastEmbedEmbeddingProvider,
    QdrantVectorStore,
    Settings,
    StaticPromptProvider,
    build_dynamo_resource,
    build_qdrant_client,
    connect_stdio,
)
from providers import build_pydantic_ai_model as build_model
from rag_api.agent import answer_question, build_orchestrator_agent

pytestmark = pytest.mark.integration

# Ignores the developer's .env, so a customised one can't point this test's
# writes at a non-local store. The subprocess gets the same URLs explicitly.
_SETTINGS = Settings(_env_file=None)
_TEST_COLLECTION = "test_rag_api_cross_process"
_DOC_ID = "test-eng-doc"

_DOCUMENT = DocumentRecord(
    doc_id=_DOC_ID,
    source_path="engineering/vpn_troubleshooting_runbook.md",
    content_hash="h1",
    acl_roles=["engineering"],
    status="active",
    updated_at=datetime(2026, 1, 1, tzinfo=UTC),
)
_CHUNK = ChunkRecord(
    chunk_id=f"{_DOC_ID}-0",
    doc_id=_DOC_ID,
    text="VPN handshake failures surface as error code ERR-VPN-712.",
    chunk_strategy="fixed",
    acl_roles=["engineering"],
    token_count=9,
)


async def _seed() -> None:
    """Puts the same document in both real stores — Qdrant (for retrieval) and
    DynamoDB (for the second real MCP call, get_document_metadata, that
    resolves the citation's source_path)."""
    dynamo = build_dynamo_resource(_SETTINGS)
    await DynamoDbDocumentRepository(dynamo.Table("documents")).put(_DOCUMENT)

    provider = FastEmbedEmbeddingProvider()
    client = build_qdrant_client(_SETTINGS)
    store = QdrantVectorStore(
        client, collection_name=_TEST_COLLECTION, vector_size=provider.dimension
    )
    vector = (await provider.embed([_CHUNK.text]))[0]
    await store.upsert([_CHUNK], [vector])  # idempotent: same point id each run
    await client.close()


async def test_rag_api_answers_via_real_mcp_subprocess() -> None:
    await _seed()

    access = AccessContext(user_id="u1", role="engineering")
    agent = build_orchestrator_agent(
        build_model(use_mock=True), StaticPromptProvider(), output_retries=2
    )

    async with connect_stdio(
        env_overrides={
            "EMBEDDING_PROVIDER": "offline",
            "USE_MOCK_LLM": "true",
            "QDRANT_COLLECTION": _TEST_COLLECTION,
            "QDRANT_URL": _SETTINGS.qdrant_url,
            "DYNAMODB_ENDPOINT_URL": _SETTINGS.dynamodb_endpoint_url,
        }
    ) as retrieval_client:
        collections = await retrieval_client.list_accessible_collections(access)
        answer = await answer_question(
            agent,
            "What error code appears for a VPN handshake failure?",
            access,
            retrieval_client,
            top_k=5,
            max_citations=5,
        )

    assert "engineering" in collections
    assert answer.answer
    # TestModel invents a dummy tool argument rather than passing the real
    # question through, so it won't necessarily retrieve by relevance — but
    # with only one chunk in this dedicated collection, any non-empty
    # dense-only search returns it regardless of the query string. What
    # this test proves is that the tool call round-tripped through a real,
    # separate OS process: a citation came back, with a real source_path
    # resolved via a second real cross-process call (get_document_metadata).
    assert answer.citations
    assert answer.citations[0].source_path == "engineering/vpn_troubleshooting_runbook.md"
