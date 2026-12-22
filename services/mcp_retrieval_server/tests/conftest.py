"""Lightweight fakes for unit-testing tools.py/hybrid_search.py without
Docker, exposed as fixtures rather than importable classes.

Exposed via fixtures rather than importing the classes directly from test
files: two sibling services each have a `tests/` package, and Python's
import system only allows one top-level "tests" module — a cross-file
`from .conftest import X` resolves against whichever "tests" package
loaded first, breaking the other (see
services/ingestion_governance/tests/conftest.py for the same pattern).
Fixtures are named to match the class they return rather than
lowercase_with_underscores, so call sites read the same as a direct import.
"""

from __future__ import annotations

import pytest
from contracts import DocumentRecord, DocumentStatus, RetrievedChunk, SparseVector


class _FakeDocumentRepository:
    def __init__(self, documents: list[DocumentRecord] | None = None) -> None:
        self._by_id = {document.doc_id: document for document in documents or []}

    async def get(self, doc_id: str) -> DocumentRecord | None:
        return self._by_id.get(doc_id)

    async def get_by_hash(self, content_hash: str) -> DocumentRecord | None:
        return next((d for d in self._by_id.values() if d.content_hash == content_hash), None)

    async def put(self, document: DocumentRecord) -> None:
        self._by_id[document.doc_id] = document

    async def list_by_status(self, status: DocumentStatus) -> list[DocumentRecord]:
        return [d for d in self._by_id.values() if d.status == status]

    async def list_all(self) -> list[DocumentRecord]:
        return list(self._by_id.values())

    async def delete(self, doc_id: str) -> None:
        self._by_id.pop(doc_id, None)


class _FakeEmbeddingProvider:
    """Dimension-1 stand-in — HybridSearchEngine never inspects vector content,
    only passes it through to the vector store, so the exact values don't matter."""

    dimension = 1

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [[float(len(text))] for text in texts]


class _FakeSparseEmbeddingProvider:
    async def embed_documents(self, texts: list[str]) -> list[SparseVector]:
        return [SparseVector(indices=[0], values=[float(len(text))]) for text in texts]

    async def embed_query(self, text: str) -> SparseVector:
        return SparseVector(indices=[0], values=[float(len(text))])


class _ScriptedVectorStore:
    """Returns one pre-programmed result list per call to `search`, in order —
    lets tests dictate exactly what each sub-query "retrieves" without needing
    real vector math."""

    def __init__(self, responses: list[list[RetrievedChunk]]) -> None:
        self._responses = responses
        self.calls: list[dict[str, object]] = []

    async def upsert(self, *args: object, **kwargs: object) -> None:
        raise NotImplementedError

    async def search(
        self, dense_vector: list[float], access: object, top_k: int, sparse_vector: object = None
    ) -> list[RetrievedChunk]:
        self.calls.append({"access": access, "top_k": top_k, "sparse_vector": sparse_vector})
        return self._responses[len(self.calls) - 1]

    async def delete_by_doc(self, doc_id: str) -> None:
        raise NotImplementedError


@pytest.fixture
def FakeDocumentRepository() -> type[_FakeDocumentRepository]:
    return _FakeDocumentRepository


@pytest.fixture
def FakeEmbeddingProvider() -> type[_FakeEmbeddingProvider]:
    return _FakeEmbeddingProvider


@pytest.fixture
def FakeSparseEmbeddingProvider() -> type[_FakeSparseEmbeddingProvider]:
    return _FakeSparseEmbeddingProvider


@pytest.fixture
def ScriptedVectorStore() -> type[_ScriptedVectorStore]:
    return _ScriptedVectorStore
