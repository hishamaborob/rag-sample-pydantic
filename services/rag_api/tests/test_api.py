from datetime import UTC, datetime

from contracts import ChunkRecord, DocumentRecord, RetrievedChunk
from fastapi.testclient import TestClient
from providers import build_pydantic_ai_model as build_model
from rag_api.agent import build_orchestrator_agent
from rag_api.main import create_app

CHUNK = ChunkRecord(
    chunk_id="eng-doc-0",
    doc_id="eng-doc",
    text="VPN handshake failures surface as error code ERR-VPN-712.",
    chunk_strategy="fixed",
    acl_roles=["engineering"],
    token_count=9,
)
DOCUMENT = DocumentRecord(
    doc_id="eng-doc",
    source_path="engineering/vpn_troubleshooting_runbook.md",
    content_hash="h",
    acl_roles=["engineering"],
    status="active",
    updated_at=datetime(2026, 1, 1, tzinfo=UTC),
)


def test_query_endpoint_returns_structured_rag_answer(FakeRetrievalClient) -> None:
    fake_client = FakeRetrievalClient(
        documents=[DOCUMENT], search_results=[RetrievedChunk(chunk=CHUNK, dense_score=0.9)]
    )
    agent = build_orchestrator_agent(build_model(use_mock=True))
    app = create_app(agent, fake_client)

    with TestClient(app) as http_client:
        response = http_client.post(
            "/query",
            json={"query": "What VPN error occurs?", "user_id": "u1", "role": "engineering"},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["answer"]
    assert body["citations"][0]["chunk_id"] == "eng-doc-0"
    assert "agent_run_ms" in body["latency_ms"]


def test_query_endpoint_rejects_unknown_role(FakeRetrievalClient) -> None:
    agent = build_orchestrator_agent(build_model(use_mock=True))
    app = create_app(agent, FakeRetrievalClient())

    with TestClient(app) as http_client:
        response = http_client.post(
            "/query", json={"query": "q", "user_id": "u1", "role": "contractor"}
        )

    assert response.status_code == 422
