"""Proves the MCP wiring itself works — tool registration, schema generation
from the Pydantic contracts, and structured-content round-tripping — as
distinct from retrieval correctness (covered by test_hybrid_search*.py).

Runs the real `MCPServer` against in-memory MCP transport streams (no
subprocess, no network, no Docker) with a fake search engine, so this is a
deterministic no-daemon test like everything else in this stage.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime

import mcp.shared.memory as mcp_memory
from contracts import ChunkRecord, DocumentRecord, RetrievedChunk
from mcp import ClientSession
from mcp_retrieval_server.retrieval.query_rewriter import build_model, build_query_rewrite_agent
from mcp_retrieval_server.server import build_server
from mcp_retrieval_server.tools import RetrievalTools
from opentelemetry import trace
from providers import StaticPromptProvider

_CANNED_CHUNK = ChunkRecord(
    chunk_id="eng-doc-0",
    doc_id="eng-doc",
    text="VPN handshake failures surface as error code ERR-VPN-712.",
    chunk_strategy="fixed",
    acl_roles=["engineering"],
    token_count=9,
)
_DOCUMENT = DocumentRecord(
    doc_id="eng-doc",
    source_path="engineering/vpn_troubleshooting_runbook.md",
    content_hash="h1",
    acl_roles=["engineering"],
    status="active",
    updated_at=datetime(2026, 1, 1, tzinfo=UTC),
)


class _CannedSearchEngine:
    async def search(self, sub_queries, access, top_k, use_hybrid):  # noqa: ANN001, ANN201
        return [RetrievedChunk(chunk=_CANNED_CHUNK, dense_score=0.9)]


@asynccontextmanager
async def _connected_session(FakeDocumentRepository) -> AsyncIterator[ClientSession]:
    """Opens a fresh server+client pair over in-memory streams, torn down
    inside the same task that created it — required by anyio's cancel-scope
    rules, which is why this is a plain context manager and not a
    pytest-asyncio fixture (a fixture's teardown runs in a different task).
    Takes the FakeDocumentRepository class as a parameter since this helper
    is itself not a test function and so can't receive pytest fixtures
    directly — callers (the tests below) request the fixture and pass it
    through."""
    tools = RetrievalTools(
        document_repo=FakeDocumentRepository([_DOCUMENT]),
        search_engine=_CannedSearchEngine(),
        query_rewrite_agent=build_query_rewrite_agent(
            build_model(use_mock=True), StaticPromptProvider()
        ),
    )
    server = build_server(tools)

    async with mcp_memory.create_client_server_memory_streams() as (client_streams, server_streams):
        server_task = asyncio.create_task(
            server._lowlevel_server.run(  # noqa: SLF001 — only path to drive in-memory streams
                *server_streams, server._lowlevel_server.create_initialization_options()
            )
        )
        try:
            async with ClientSession(*client_streams) as session:
                await session.initialize()
                yield session
        finally:
            server_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await server_task


async def test_all_three_tools_are_registered(FakeDocumentRepository) -> None:
    async with _connected_session(FakeDocumentRepository) as session:
        tools = await session.list_tools()
        names = {tool.name for tool in tools.tools}
        expected = {"search_knowledge_base", "get_document_metadata", "list_accessible_collections"}
        assert names == expected


async def test_search_knowledge_base_round_trips_structured_chunks(FakeDocumentRepository) -> None:
    async with _connected_session(FakeDocumentRepository) as session:
        access = {"user_id": "u1", "role": "engineering"}
        result = await session.call_tool(
            "search_knowledge_base",
            {"request": {"query": "VPN error code?", "access": access}},
        )
        chunks = result.structured_content["result"]
        assert len(chunks) == 1
        assert chunks[0]["chunk"]["chunk_id"] == "eng-doc-0"
        assert "ERR-VPN-712" in chunks[0]["chunk"]["text"]


async def test_get_document_metadata_round_trips(FakeDocumentRepository) -> None:
    async with _connected_session(FakeDocumentRepository) as session:
        result = await session.call_tool("get_document_metadata", {"doc_id": "eng-doc"})
        source_path = result.structured_content["result"]["source_path"]
        assert source_path == "engineering/vpn_troubleshooting_runbook.md"


async def test_list_accessible_collections_round_trips(FakeDocumentRepository) -> None:
    async with _connected_session(FakeDocumentRepository) as session:
        result = await session.call_tool(
            "list_accessible_collections", {"access": {"user_id": "u1", "role": "engineering"}}
        )
        assert result.structured_content["result"] == ["engineering"]


async def test_server_spans_join_the_callers_trace(FakeDocumentRepository, record_spans) -> None:
    async with _connected_session(FakeDocumentRepository) as session:
        spans = record_spans()
        with trace.get_tracer("test").start_as_current_span("caller") as caller:
            await session.call_tool(
                "search_knowledge_base",
                {"request": {"query": "q", "access": {"user_id": "u1", "role": "engineering"}}},
            )

    by_name = {s.name: s for s in spans()}
    rewrite = by_name["query_rewrite"]
    server_call = by_name["tools/call search_knowledge_base"]
    assert rewrite.context.trace_id == caller.get_span_context().trace_id
    assert rewrite.parent.span_id == server_call.context.span_id
    assert (
        server_call.parent.span_id
        == by_name["MCP send tools/call search_knowledge_base"].context.span_id
    )
