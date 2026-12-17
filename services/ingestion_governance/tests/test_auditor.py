from datetime import UTC, datetime

import pytest
from contracts import DocumentRecord
from ingestion_governance.auditor import DuplicateAuditor

from .conftest import InMemoryDocumentRepository


@pytest.fixture
def repo() -> InMemoryDocumentRepository:
    return InMemoryDocumentRepository()


async def test_new_document_is_ingested(repo: InMemoryDocumentRepository) -> None:
    auditor = DuplicateAuditor(repo)
    result = await auditor.audit("doc-1", "hash-a", {"status": "active"})
    assert result.action == "ingest"
    assert result.status == "active"
    assert "new document" in result.reason


async def test_unchanged_hash_is_skipped(repo: InMemoryDocumentRepository) -> None:
    await repo.put(
        DocumentRecord(
            doc_id="doc-1",
            source_path="hr/x.md",
            content_hash="hash-a",
            acl_roles=["hr"],
            status="active",
            updated_at=datetime(2026, 1, 1, tzinfo=UTC),
        )
    )
    auditor = DuplicateAuditor(repo)
    result = await auditor.audit("doc-1", "hash-a", {"status": "active"})
    assert result.action == "skip"


async def test_changed_hash_for_known_doc_is_reingested(repo: InMemoryDocumentRepository) -> None:
    await repo.put(
        DocumentRecord(
            doc_id="doc-1",
            source_path="hr/x.md",
            content_hash="hash-a",
            acl_roles=["hr"],
            status="active",
            updated_at=datetime(2026, 1, 1, tzinfo=UTC),
        )
    )
    auditor = DuplicateAuditor(repo)
    result = await auditor.audit("doc-1", "hash-b", {"status": "active"})
    assert result.action == "ingest"
    assert "content changed" in result.reason


async def test_byte_identical_content_under_new_doc_id_is_flagged_duplicate(
    repo: InMemoryDocumentRepository,
) -> None:
    await repo.put(
        DocumentRecord(
            doc_id="hr--pto_policy_2026_final",
            source_path="hr/pto_policy_2026_final.md",
            content_hash="shared-hash",
            acl_roles=["employee", "hr"],
            status="active",
            updated_at=datetime(2026, 1, 1, tzinfo=UTC),
        )
    )
    auditor = DuplicateAuditor(repo)
    result = await auditor.audit(
        "hr--pto_policy_2026_final_copy", "shared-hash", {"status": "active"}
    )
    assert result.action == "ingest"
    assert result.status == "duplicate"


async def test_front_matter_superseded_status_is_respected(
    repo: InMemoryDocumentRepository,
) -> None:
    auditor = DuplicateAuditor(repo)
    result = await auditor.audit(
        "hr--pto_policy_2024_draft",
        "draft-hash",
        {"status": "superseded", "superseded_by": "pto_policy_2026_final.md"},
    )
    assert result.action == "ingest"
    assert result.status == "superseded"
    assert result.superseded_by == "pto_policy_2026_final.md"
