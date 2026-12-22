"""Fakes for unit-testing runner.py without Docker or a running rag_api.
Exposed as fixtures, not importable classes — see
services/ingestion_governance/tests/conftest.py for why."""

from __future__ import annotations

import pytest
from contracts import AccessContext, ChunkRecord, DocumentRecord, RetrievedChunk


class _ScriptedRetrievalClient:
    """Returns the same canned retrieval result for every search call."""

    def __init__(self, chunk_ids: list[str]) -> None:
        self._results = [
            RetrievedChunk(
                chunk=ChunkRecord(
                    chunk_id=chunk_id,
                    doc_id=chunk_id.rsplit("-", 2)[0],
                    text=f"Text for {chunk_id}.",
                    chunk_strategy="fixed",
                    acl_roles=["public"],
                    token_count=3,
                ),
                dense_score=1.0,
            )
            for chunk_id in chunk_ids
        ]

    async def search_knowledge_base(self, request: object) -> list[RetrievedChunk]:
        return self._results

    async def get_document_metadata(self, doc_id: str) -> DocumentRecord | None:
        return None

    async def list_accessible_collections(self, access: AccessContext) -> list[str]:
        return []


@pytest.fixture
def ScriptedRetrievalClient() -> type[_ScriptedRetrievalClient]:
    return _ScriptedRetrievalClient
