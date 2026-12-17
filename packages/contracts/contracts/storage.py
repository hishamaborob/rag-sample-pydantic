"""Swappable storage interfaces: DynamoDB repositories and the vector store.

services/rag_api and services/mcp_retrieval_server depend on these Protocols,
never on boto3 or qdrant-client directly — so the backing store can change
without touching retrieval or orchestration logic.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from .models import (
    AccessContext,
    ChunkRecord,
    DocumentRecord,
    DocumentStatus,
    FeedbackEvent,
    RetrievedChunk,
)


@runtime_checkable
class DocumentRepository(Protocol):
    """DynamoDB-backed manifest of ingested documents."""

    async def get(self, doc_id: str) -> DocumentRecord | None: ...
    async def get_by_hash(self, content_hash: str) -> DocumentRecord | None: ...
    async def put(self, document: DocumentRecord) -> None: ...
    async def list_by_status(self, status: DocumentStatus) -> list[DocumentRecord]: ...
    async def delete(self, doc_id: str) -> None: ...


@runtime_checkable
class ChunkRepository(Protocol):
    """DynamoDB-backed chunk metadata, keyed by owning document."""

    async def put_many(self, chunks: list[ChunkRecord]) -> None: ...
    async def list_by_doc(self, doc_id: str) -> list[ChunkRecord]: ...
    async def delete_by_doc(self, doc_id: str) -> None: ...


@runtime_checkable
class VectorStore(Protocol):
    """Qdrant-backed dense/sparse index with pre-retrieval ACL filtering."""

    async def upsert(self, chunks: list[ChunkRecord], vectors: list[list[float]]) -> None: ...

    async def search(
        self,
        query_vector: list[float],
        access: AccessContext,
        top_k: int,
    ) -> list[RetrievedChunk]: ...

    async def delete_by_doc(self, doc_id: str) -> None: ...


@runtime_checkable
class FeedbackRepository(Protocol):
    """DynamoDB-backed store for Yes/No feedback events."""

    async def put(self, event: FeedbackEvent) -> None: ...
