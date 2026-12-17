"""Duplicate / stale-version auditing and hash-diff change detection.

Three checks, in order:
1. Hash-diff: if the stored DocumentRecord for this doc_id already has this
   exact content_hash, there is nothing to do — this is what makes
   re-ingestion incremental.
2. Content-addressed duplicate detection: if some *other* doc_id already has
   this exact content_hash, this file is a byte-identical duplicate,
   regardless of what its front matter claims.
3. Otherwise, trust the front matter's `status`/`superseded_by` — detecting
   *near*-duplicate stale drafts (not byte-identical) is a semantic
   similarity problem, out of scope for a hash-based auditor. Real systems
   add embedding-similarity dedup on top of this for that case.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from contracts import DocumentRepository, DocumentStatus

AuditAction = Literal["skip", "ingest"]


@dataclass(frozen=True)
class AuditResult:
    action: AuditAction
    status: DocumentStatus
    reason: str
    superseded_by: str | None = None


class DuplicateAuditor:
    def __init__(self, document_repo: DocumentRepository) -> None:
        self._document_repo = document_repo

    async def audit(
        self, doc_id: str, content_hash: str, front_matter: dict[str, Any]
    ) -> AuditResult:
        existing = await self._document_repo.get(doc_id)
        if existing is not None and existing.content_hash == content_hash:
            return AuditResult(
                action="skip", status=existing.status, reason="unchanged (content hash match)"
            )

        duplicate_of = await self._document_repo.get_by_hash(content_hash)
        if duplicate_of is not None and duplicate_of.doc_id != doc_id:
            return AuditResult(
                action="ingest",
                status="duplicate",
                reason=f"byte-identical content to existing document '{duplicate_of.doc_id}'",
            )

        status: DocumentStatus = front_matter.get("status", "active")
        superseded_by = front_matter.get("superseded_by")
        reason = "new document" if existing is None else "content changed since last ingest"
        return AuditResult(
            action="ingest", status=status, reason=reason, superseded_by=superseded_by
        )
