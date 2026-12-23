"""Fake RetrievalClient, exposed as a fixture rather than an importable class
— see services/ingestion_governance/tests/conftest.py for why (sibling
`tests` packages across services collide on direct cross-file imports)."""

from __future__ import annotations

import pytest
from contracts import AccessContext, DocumentRecord, FeedbackEvent, RetrievalRequest, RetrievedChunk


class _FakeRetrievalClient:
    def __init__(
        self,
        documents: list[DocumentRecord] | None = None,
        search_results: list[RetrievedChunk] | None = None,
    ) -> None:
        self._documents = {document.doc_id: document for document in documents or []}
        self._search_results = search_results or []
        self.search_call_count = 0
        self.search_requests: list[RetrievalRequest] = []

    async def search_knowledge_base(self, request: RetrievalRequest) -> list[RetrievedChunk]:
        self.search_call_count += 1
        self.search_requests.append(request)
        return self._search_results

    async def get_document_metadata(self, doc_id: str) -> DocumentRecord | None:
        return self._documents.get(doc_id)

    async def list_accessible_collections(self, access: AccessContext) -> list[str]:
        return sorted(
            {
                document.source_path.split("/", 1)[0]
                for document in self._documents.values()
                if access.role in document.acl_roles or "public" in document.acl_roles
            }
        )


@pytest.fixture
def FakeRetrievalClient() -> type[_FakeRetrievalClient]:
    return _FakeRetrievalClient


class _FakeFeedbackRepository:
    def __init__(self) -> None:
        self.events: list[FeedbackEvent] = []

    async def put(self, event: FeedbackEvent) -> None:
        self.events.append(event)


@pytest.fixture
def FakeFeedbackRepository() -> type[_FakeFeedbackRepository]:
    return _FakeFeedbackRepository
