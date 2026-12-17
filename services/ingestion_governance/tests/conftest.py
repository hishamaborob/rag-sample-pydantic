"""In-memory fakes for the storage Protocols, used by unit tests that
shouldn't need Docker. Each one deliberately implements the same Protocol
the DynamoDB/Qdrant adapters do — that's the point of depending on
Protocols rather than concrete classes."""

from __future__ import annotations

from contracts import ChunkRecord, DocumentRecord, DocumentStatus


class InMemoryDocumentRepository:
    def __init__(self) -> None:
        self._by_id: dict[str, DocumentRecord] = {}

    async def get(self, doc_id: str) -> DocumentRecord | None:
        return self._by_id.get(doc_id)

    async def get_by_hash(self, content_hash: str) -> DocumentRecord | None:
        for document in self._by_id.values():
            if document.content_hash == content_hash:
                return document
        return None

    async def put(self, document: DocumentRecord) -> None:
        self._by_id[document.doc_id] = document

    async def list_by_status(self, status: DocumentStatus) -> list[DocumentRecord]:
        return [d for d in self._by_id.values() if d.status == status]

    async def delete(self, doc_id: str) -> None:
        self._by_id.pop(doc_id, None)


class InMemoryChunkRepository:
    def __init__(self) -> None:
        self._by_doc: dict[str, list[ChunkRecord]] = {}

    async def put_many(self, chunks: list[ChunkRecord]) -> None:
        for chunk in chunks:
            self._by_doc.setdefault(chunk.doc_id, []).append(chunk)

    async def list_by_doc(self, doc_id: str) -> list[ChunkRecord]:
        return list(self._by_doc.get(doc_id, []))

    async def delete_by_doc(self, doc_id: str) -> None:
        self._by_doc.pop(doc_id, None)
