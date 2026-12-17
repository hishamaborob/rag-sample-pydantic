"""The only module allowed to import the `mcp` client primitives directly.

`agent.py` depends on the `RetrievalClient` Protocol below, never on
`mcp.ClientSession` — this is the Tool Boundary from docs/00-architecture.md
§5: the orchestrator agent talks to storage only through MCP tool calls,
never by importing Qdrant/DynamoDB adapters itself.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any, Protocol, runtime_checkable

from contracts import AccessContext, DocumentRecord, RetrievalRequest, RetrievedChunk
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.types import CallToolResult

DEFAULT_COMMAND = "uv"
DEFAULT_ARGS = ("run", "mcp-retrieval-server")


class McpToolError(RuntimeError):
    """Raised when an MCP tool call fails server-side — carries the server's
    own error text instead of surfacing a confusing TypeError from indexing
    into a missing `structured_content`."""


def _unwrap(tool_name: str, result: CallToolResult) -> Any:
    if result.is_error or result.structured_content is None:
        message = "; ".join(
            part.text for part in result.content if hasattr(part, "text")
        ) or "no error detail returned"
        raise McpToolError(f"MCP tool '{tool_name}' failed: {message}")
    return result.structured_content["result"]


@runtime_checkable
class RetrievalClient(Protocol):
    async def search_knowledge_base(self, request: RetrievalRequest) -> list[RetrievedChunk]: ...
    async def get_document_metadata(self, doc_id: str) -> DocumentRecord | None: ...
    async def list_accessible_collections(self, access: AccessContext) -> list[str]: ...


class McpRetrievalClient:
    """Satisfies RetrievalClient by calling the three MCP tools over a live `ClientSession`."""

    def __init__(self, session: ClientSession) -> None:
        self._session = session

    async def search_knowledge_base(self, request: RetrievalRequest) -> list[RetrievedChunk]:
        result = await self._session.call_tool(
            "search_knowledge_base", {"request": request.model_dump(mode="json")}
        )
        items = _unwrap("search_knowledge_base", result)
        return [RetrievedChunk.model_validate(item) for item in items]

    async def get_document_metadata(self, doc_id: str) -> DocumentRecord | None:
        result = await self._session.call_tool("get_document_metadata", {"doc_id": doc_id})
        data = _unwrap("get_document_metadata", result)
        return DocumentRecord.model_validate(data) if data else None

    async def list_accessible_collections(self, access: AccessContext) -> list[str]:
        result = await self._session.call_tool(
            "list_accessible_collections", {"access": access.model_dump(mode="json")}
        )
        return list(_unwrap("list_accessible_collections", result))


@asynccontextmanager
async def connect_stdio(
    command: str = DEFAULT_COMMAND,
    args: tuple[str, ...] = DEFAULT_ARGS,
    env_overrides: dict[str, str] | None = None,
) -> AsyncIterator[McpRetrievalClient]:
    """Spawns `mcp_retrieval_server` as a subprocess and connects over its stdio pipes.

    `env_overrides` is merged onto a copy of the current environment (not a
    replacement) — passing just `{"EMBEDDING_PROVIDER": "offline"}` still
    keeps `PATH` intact so `command="uv"` resolves correctly.
    """
    env = {**os.environ, **(env_overrides or {})}
    server_params = StdioServerParameters(command=command, args=list(args), env=env)
    async with stdio_client(server_params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            yield McpRetrievalClient(session)
