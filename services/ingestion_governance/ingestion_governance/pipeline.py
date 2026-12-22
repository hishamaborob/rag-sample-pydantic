"""Orchestrates load -> hash -> audit -> chunk -> embed -> write.

Depends only on the Protocols from `contracts` (DocumentRepository,
ChunkRepository, VectorStore, EmbeddingProvider, Chunker), injected by the
caller — see `cli.py` for how concrete adapters are wired in. Nothing here
imports boto3, qdrant-client, or an Ollama client directly.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from contracts import (
    Chunker,
    ChunkRecord,
    DocumentRecord,
    DocumentRepository,
    EmbeddingProvider,
    SparseEmbeddingProvider,
)
from contracts.storage import ChunkRepository, VectorStore

from .acl_mapper import resolve_acl_roles
from .auditor import DuplicateAuditor
from .hashing import compute_content_hash
from .loader import RawDocument, load_documents

IngestAction = Literal["ingest", "skip", "prune"]


@dataclass(frozen=True)
class IngestOutcome:
    doc_id: str
    action: IngestAction
    reason: str
    chunk_count: int


def document_id_for(relative_path: str) -> str:
    """Deterministic doc_id from a source path — stable across re-ingests."""
    stem = relative_path.rsplit(".", 1)[0]
    return stem.replace("/", "--")


@dataclass
class IngestionPipeline:
    document_repo: DocumentRepository
    chunk_repo: ChunkRepository
    vector_store: VectorStore
    embedding_provider: EmbeddingProvider
    chunker: Chunker
    auditor: DuplicateAuditor
    sparse_embedding_provider: SparseEmbeddingProvider | None = None

    async def ingest_path(self, root: Path) -> list[IngestOutcome]:
        raw_documents = load_documents(root)
        outcomes = [await self.ingest_document(raw) for raw in raw_documents]
        outcomes.extend(await self.prune_deleted(raw_documents))
        return outcomes

    async def ingest_document(self, raw: RawDocument) -> IngestOutcome:
        content_hash = compute_content_hash(raw.raw_bytes)
        doc_id = raw.front_matter.get("doc_id") or document_id_for(raw.relative_path)
        audit = await self.auditor.audit(doc_id, content_hash, raw.front_matter)

        if audit.action == "skip":
            return IngestOutcome(doc_id=doc_id, action="skip", reason=audit.reason, chunk_count=0)

        acl_roles = resolve_acl_roles(raw.front_matter, raw.relative_path)
        document = DocumentRecord(
            doc_id=doc_id,
            source_path=raw.relative_path,
            content_hash=content_hash,
            acl_roles=acl_roles,
            status=audit.status,
            superseded_by=audit.superseded_by,
            updated_at=datetime.now(UTC),
        )

        # Clear whatever was indexed before unconditionally — covers both a
        # content change and a status transition (e.g. active -> superseded).
        await self.chunk_repo.delete_by_doc(doc_id)
        await self.vector_store.delete_by_doc(doc_id)

        chunks: list[ChunkRecord] = []
        if document.status == "active":
            chunks = self.chunker.chunk(document, raw.body)
            if chunks:
                chunk_texts = [chunk.text for chunk in chunks]
                vectors = await self.embedding_provider.embed(chunk_texts)
                sparse_vectors = (
                    await self.sparse_embedding_provider.embed_documents(chunk_texts)
                    if self.sparse_embedding_provider is not None
                    else None
                )
                await self.chunk_repo.put_many(chunks)
                await self.vector_store.upsert(chunks, vectors, sparse_vectors)
        # Non-active documents (superseded/duplicate) are still tracked in
        # DynamoDB — get_document_metadata can still explain what superseded
        # them — but are never searchable: that's the whole point of
        # flagging them in the first place (docs/01-phase1-data-governance.md).

        await self.document_repo.put(document)

        return IngestOutcome(
            doc_id=doc_id, action="ingest", reason=audit.reason, chunk_count=len(chunks)
        )

    async def prune_deleted(self, raw_documents: list[RawDocument]) -> list[IngestOutcome]:
        """Removes documents (and their chunks/vectors) whose source file no
        longer exists on disk — the "deletes" half of incremental re-indexing;
        `ingest_document` already handles the "updates" half via hash-diff."""
        current_doc_ids = {
            raw.front_matter.get("doc_id") or document_id_for(raw.relative_path)
            for raw in raw_documents
        }
        outcomes = []
        for document in await self.document_repo.list_all():
            if document.doc_id in current_doc_ids:
                continue
            await self.chunk_repo.delete_by_doc(document.doc_id)
            await self.vector_store.delete_by_doc(document.doc_id)
            await self.document_repo.delete(document.doc_id)
            outcomes.append(
                IngestOutcome(
                    doc_id=document.doc_id,
                    action="prune",
                    reason="source file no longer present on disk",
                    chunk_count=0,
                )
            )
        return outcomes
