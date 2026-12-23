"""Tool implementations behind the three MCP tools, testable without MCP.

`server.py` wires concrete adapters and registers thin `@mcp.tool()`
wrappers that just call these methods — so every test in this stage calls
`RetrievalTools` directly, and only one test exercises the actual stdio
transport, to prove the wiring itself works.
"""

from __future__ import annotations

from dataclasses import dataclass

from contracts import (
    AccessContext,
    DocumentRecord,
    DocumentRepository,
    RetrievalRequest,
    RetrievedChunk,
)
from opentelemetry import trace
from pydantic_ai import Agent

from .retrieval.hybrid_search import HybridSearchEngine
from .retrieval.query_rewriter import QueryPlan, decompose_query

_tracer = trace.get_tracer(__name__)


@dataclass
class RetrievalTools:
    document_repo: DocumentRepository
    search_engine: HybridSearchEngine
    query_rewrite_agent: Agent[AccessContext, QueryPlan]

    async def search_knowledge_base(self, request: RetrievalRequest) -> list[RetrievedChunk]:
        with _tracer.start_as_current_span("query_rewrite"):
            plan = await decompose_query(self.query_rewrite_agent, request.query, request.access)
        # Dedup while keeping order; the original query always leads, since the
        # rewrite agent's plan is additive recall, never a trusted replacement
        # (see query_rewriter.py docstring — TestModel's plan ignores the prompt).
        sub_queries = list(dict.fromkeys([request.query, *plan.sub_queries]))
        return await self.search_engine.search(
            sub_queries, request.access, request.top_k, request.use_hybrid
        )

    async def get_document_metadata(self, doc_id: str) -> DocumentRecord | None:
        return await self.document_repo.get(doc_id)

    async def list_accessible_collections(self, access: AccessContext) -> list[str]:
        documents = await self.document_repo.list_by_status("active")
        visible_folders = {
            document.source_path.split("/", 1)[0]
            for document in documents
            if access.role in document.acl_roles or "public" in document.acl_roles
        }
        return sorted(visible_folders)
