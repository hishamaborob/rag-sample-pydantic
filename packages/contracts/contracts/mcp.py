"""Client-side contract for talking to services/mcp_retrieval_server.

Both services/rag_api and services/eval_runner depend on this Protocol,
never on `mcp.ClientSession` directly — the concrete adapter
(`providers.mcp_client.McpRetrievalClient`) lives in packages/providers so
neither service has to depend on the other to reuse it.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from .models import AccessContext, DocumentRecord, RetrievalRequest, RetrievedChunk


@runtime_checkable
class RetrievalClient(Protocol):
    async def search_knowledge_base(self, request: RetrievalRequest) -> list[RetrievedChunk]: ...
    async def get_document_metadata(self, doc_id: str) -> DocumentRecord | None: ...
    async def list_accessible_collections(self, access: AccessContext) -> list[str]: ...
