from datetime import UTC, datetime

from contracts import ChunkRecord, DocumentRecord, RetrievedChunk
from fastapi.testclient import TestClient
from providers import Settings, StaticPromptProvider
from providers import build_pydantic_ai_model as build_model
from rag_api.agent import build_orchestrator_agent
from rag_api.main import _tracing_status, create_app

SETTINGS = Settings(_env_file=None, retrieval_top_k=3)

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


def test_query_endpoint_returns_structured_rag_answer(
    FakeRetrievalClient, FakeFeedbackRepository
) -> None:
    fake_client = FakeRetrievalClient(
        documents=[DOCUMENT], search_results=[RetrievedChunk(chunk=CHUNK, dense_score=0.9)]
    )
    agent = build_orchestrator_agent(
        build_model(use_mock=True), StaticPromptProvider(), output_retries=2
    )
    app = create_app(agent, fake_client, FakeFeedbackRepository(), SETTINGS)

    with TestClient(app) as http_client:
        response = http_client.post(
            "/query",
            json={"query": "What VPN error occurs?", "user_id": "u1", "role": "engineering"},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["answer_id"]
    assert body["answer"]
    assert body["citations"][0]["chunk_id"] == "eng-doc-0"
    assert "agent_run_ms" in body["latency_ms"]
    assert "retrieval_ms" in body["latency_ms"]
    assert "total_ms" in body["latency_ms"]


def test_query_endpoint_rejects_unknown_role(FakeRetrievalClient, FakeFeedbackRepository) -> None:
    agent = build_orchestrator_agent(
        build_model(use_mock=True), StaticPromptProvider(), output_retries=2
    )
    app = create_app(agent, FakeRetrievalClient(), FakeFeedbackRepository(), SETTINGS)

    with TestClient(app) as http_client:
        response = http_client.post(
            "/query", json={"query": "q", "user_id": "u1", "role": "contractor"}
        )

    assert response.status_code == 422


def test_feedback_endpoint_persists_event(FakeRetrievalClient, FakeFeedbackRepository) -> None:
    agent = build_orchestrator_agent(
        build_model(use_mock=True), StaticPromptProvider(), output_retries=2
    )
    feedback_repo = FakeFeedbackRepository()
    app = create_app(agent, FakeRetrievalClient(), feedback_repo, SETTINGS)

    with TestClient(app) as http_client:
        response = http_client.post(
            "/feedback",
            json={
                "query": "What VPN error occurs?",
                "answer_id": "abc123",
                "helpful": True,
                "user_id": "u1",
            },
        )

    assert response.status_code == 201
    assert len(feedback_repo.events) == 1
    assert feedback_repo.events[0].answer_id == "abc123"
    assert feedback_repo.events[0].helpful is True


def test_metrics_endpoint_exposes_prometheus_text(
    FakeRetrievalClient, FakeFeedbackRepository
) -> None:
    agent = build_orchestrator_agent(
        build_model(use_mock=True), StaticPromptProvider(), output_retries=2
    )
    app = create_app(agent, FakeRetrievalClient(), FakeFeedbackRepository(), SETTINGS)

    with TestClient(app) as http_client:
        http_client.post(
            "/query", json={"query": "anything", "user_id": "u1", "role": "engineering"}
        )
        response = http_client.get("/metrics")

    assert response.status_code == 200
    assert "rag_e2e_latency_seconds" in response.text
    assert "rag_stage_latency_seconds" in response.text


def _post_query_with(top_k: int | None, FakeRetrievalClient, FakeFeedbackRepository):
    fake_client = FakeRetrievalClient(
        documents=[DOCUMENT], search_results=[RetrievedChunk(chunk=CHUNK, dense_score=0.9)]
    )
    agent = build_orchestrator_agent(
        build_model(use_mock=True), StaticPromptProvider(), output_retries=2
    )
    app = create_app(agent, fake_client, FakeFeedbackRepository(), SETTINGS)
    body = {"query": "q", "user_id": "u1", "role": "engineering"}
    if top_k is not None:
        body["top_k"] = top_k
    with TestClient(app) as http_client:
        response = http_client.post("/query", json=body)
    return response, fake_client


def test_query_top_k_reaches_retrieval(FakeRetrievalClient, FakeFeedbackRepository) -> None:
    _, client = _post_query_with(10, FakeRetrievalClient, FakeFeedbackRepository)

    assert {request.top_k for request in client.search_requests} == {10}


def test_query_without_top_k_uses_configured_default(
    FakeRetrievalClient, FakeFeedbackRepository
) -> None:
    _, client = _post_query_with(None, FakeRetrievalClient, FakeFeedbackRepository)

    assert {request.top_k for request in client.search_requests} == {3}


def test_query_rejects_out_of_range_top_k(FakeRetrievalClient, FakeFeedbackRepository) -> None:
    response, client = _post_query_with(51, FakeRetrievalClient, FakeFeedbackRepository)

    assert response.status_code == 422
    assert client.search_call_count == 0


def test_only_queries_are_traced_once(
    FakeRetrievalClient, FakeFeedbackRepository, record_spans
) -> None:
    spans = record_spans()
    agent = build_orchestrator_agent(
        build_model(use_mock=True), StaticPromptProvider(), output_retries=0
    )
    client = TestClient(
        create_app(agent, FakeRetrievalClient(), FakeFeedbackRepository(), SETTINGS)
    )

    client.get("/metrics")
    client.post("/query", json={"query": "q", "user_id": "u1", "role": "hr"})

    assert [s.name for s in spans() if s.parent is None] == ["rag_query"]


def test_startup_message_says_how_to_turn_tracing_on() -> None:
    assert "off" in _tracing_status(SETTINGS, enabled=False)
    assert ".env.example" in _tracing_status(SETTINGS, enabled=False)
    assert "on (http" in _tracing_status(SETTINGS, enabled=True)
