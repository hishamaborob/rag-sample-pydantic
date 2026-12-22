from datetime import UTC, datetime

import pytest
from contracts import (
    AccessContext,
    ChunkRecord,
    Citation,
    DocumentRecord,
    EvalCase,
    FeedbackEvent,
    RAGAnswer,
    RetrievalRequest,
    RetrievedChunk,
)
from pydantic import ValidationError


def test_document_record_round_trip() -> None:
    doc = DocumentRecord(
        doc_id="doc-1",
        source_path="hr/pto_policy_2026_final.md",
        content_hash="abc123",
        acl_roles=["employee", "hr"],
        status="active",
        updated_at=datetime(2026, 1, 10, tzinfo=UTC),
    )
    assert doc.version == 1
    assert DocumentRecord.model_validate_json(doc.model_dump_json()) == doc


def test_document_record_rejects_unknown_role() -> None:
    with pytest.raises(ValidationError):
        DocumentRecord(
            doc_id="doc-2",
            source_path="x.md",
            content_hash="deadbeef",
            acl_roles=["contractor"],  # not a valid Role
            updated_at=datetime(2026, 1, 10, tzinfo=UTC),
        )


def test_retrieval_request_top_k_bounds() -> None:
    access = AccessContext(user_id="u1", role="finance")
    req = RetrievalRequest(query="expense limit", access=access)
    assert req.top_k == 8
    assert req.use_hybrid is True

    with pytest.raises(ValidationError):
        RetrievalRequest(query="x", access=access, top_k=0)


def test_rag_answer_defaults_and_citations() -> None:
    chunk = ChunkRecord(
        chunk_id="c1",
        doc_id="doc-1",
        text="Expenses over the limit trigger POL-FIN-409.",
        chunk_strategy="structure_aware",
        acl_roles=["finance"],
        token_count=9,
    )
    retrieved = RetrievedChunk(chunk=chunk, dense_score=0.82, sparse_score=1.4)
    answer = RAGAnswer(
        answer_id="a1",
        answer="See POL-FIN-409.",
        citations=[
            Citation(
                doc_id="doc-1",
                chunk_id="c1",
                source_path="finance/expense_policy.md",
                snippet=chunk.text,
            )
        ],
    )
    assert retrieved.rerank_score is None
    assert answer.guardrail_flags == []
    assert answer.latency_ms == {}


def test_eval_case_and_feedback_event_are_valid() -> None:
    case = EvalCase(
        case_id="case-1",
        question="What is the VPN error code for a failed handshake?",
        expected_chunk_ids=["c42"],
        expected_answer="ERR-VPN-712",
        role="engineering",
    )
    feedback = FeedbackEvent(
        feedback_id="fb-1",
        query=case.question,
        answer_id="ans-1",
        helpful=True,
        user_id="u1",
        timestamp=datetime(2026, 1, 10, tzinfo=UTC),
    )
    assert case.role == "engineering"
    assert feedback.helpful is True
