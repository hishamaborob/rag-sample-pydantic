"""In-memory fakes for the storage Protocols, exposed as fixtures.

Exposed via fixtures rather than importing the classes directly from test
files: two sibling services each have a `tests/` package, and Python's
import system only allows one top-level "tests" module — a cross-file
`from .conftest import X` resolves against whichever "tests" package
loaded first, breaking the other. Fixtures sidestep that entirely (pytest's
own discovery mechanism, not a Python import), so the fixtures here are
named to match the class they return instead of lowercase_with_underscores.
"""

from __future__ import annotations

import pytest
from contracts import ChunkRecord, DocumentRecord, DocumentStatus


class _InMemoryDocumentRepository:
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

    async def list_all(self) -> list[DocumentRecord]:
        return list(self._by_id.values())

    async def delete(self, doc_id: str) -> None:
        self._by_id.pop(doc_id, None)


class _InMemoryChunkRepository:
    def __init__(self) -> None:
        self._by_doc: dict[str, list[ChunkRecord]] = {}

    async def put_many(self, chunks: list[ChunkRecord]) -> None:
        for chunk in chunks:
            self._by_doc.setdefault(chunk.doc_id, []).append(chunk)

    async def list_by_doc(self, doc_id: str) -> list[ChunkRecord]:
        return list(self._by_doc.get(doc_id, []))

    async def delete_by_doc(self, doc_id: str) -> None:
        self._by_doc.pop(doc_id, None)


class _InMemoryVectorStore:
    """Records every call instead of doing real vector math — used to prove
    the pipeline calls upsert/delete_by_doc correctly, not to test search."""

    def __init__(self) -> None:
        self.upserted_doc_ids: list[str] = []
        self.deleted_doc_ids: list[str] = []

    async def upsert(self, chunks: list[ChunkRecord], dense_vectors, sparse_vectors=None) -> None:
        self.upserted_doc_ids.extend(chunk.doc_id for chunk in chunks)

    async def search(self, dense_vector, access, top_k, sparse_vector=None):
        raise NotImplementedError

    async def delete_by_doc(self, doc_id: str) -> None:
        self.deleted_doc_ids.append(doc_id)


@pytest.fixture
def InMemoryDocumentRepository() -> type[_InMemoryDocumentRepository]:
    return _InMemoryDocumentRepository


@pytest.fixture
def InMemoryChunkRepository() -> type[_InMemoryChunkRepository]:
    return _InMemoryChunkRepository


@pytest.fixture
def InMemoryVectorStore() -> type[_InMemoryVectorStore]:
    return _InMemoryVectorStore
