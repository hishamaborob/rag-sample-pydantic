from datetime import UTC, datetime

from contracts import AccessContext, ChunkRecord, DocumentRecord, RetrievedChunk
from rag_api.agent import answer_question, build_model, build_orchestrator_agent

ACCESS = AccessContext(user_id="u1", role="engineering")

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


async def test_answer_question_builds_citations_from_retrieved_chunks(
    FakeRetrievalClient,
) -> None:
    client = FakeRetrievalClient(
        documents=[DOCUMENT], search_results=[RetrievedChunk(chunk=CHUNK, dense_score=0.9)]
    )
    agent = build_orchestrator_agent(build_model(use_mock=True))

    answer = await answer_question(agent, "What VPN error occurs?", ACCESS, client)

    assert answer.answer
    assert len(answer.citations) == 1
    citation = answer.citations[0]
    assert citation.chunk_id == "eng-doc-0"
    assert citation.doc_id == "eng-doc"
    assert citation.source_path == "engineering/vpn_troubleshooting_runbook.md"
    assert "agent_run_ms" in answer.latency_ms


async def test_answer_question_with_no_results_still_returns_an_answer(
    FakeRetrievalClient,
) -> None:
    client = FakeRetrievalClient(documents=[], search_results=[])
    agent = build_orchestrator_agent(build_model(use_mock=True))

    answer = await answer_question(agent, "anything", ACCESS, client)

    assert answer.answer
    assert answer.citations == []


async def test_citations_are_deduped_by_chunk_id(FakeRetrievalClient) -> None:
    results = [RetrievedChunk(chunk=CHUNK, dense_score=0.9) for _ in range(10)]
    client = FakeRetrievalClient(documents=[DOCUMENT], search_results=results)
    agent = build_orchestrator_agent(build_model(use_mock=True))

    answer = await answer_question(agent, "q", ACCESS, client)

    assert len(answer.citations) == 1
