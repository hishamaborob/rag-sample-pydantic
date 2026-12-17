# services/rag_api

FastAPI + PydanticAI orchestrator agent. Connects to `services/mcp_retrieval_server` as a real MCP client (a separate OS process, stdio transport) — never imports storage adapters directly. Builds structured citations programmatically from whatever chunks the agent's tool calls actually retrieved.

```bash
uv run rag-api   # spawns mcp-retrieval-server itself; needs a running Ollama daemon for the real path
```

`POST /query` — `{"query": str, "user_id": str, "role": Role, "top_k"?: int}` → `RAGAnswer`.

Guardrails, caching, tracing, `/metrics`, and `/feedback` land in Stage 3/4. See [`docs/02-phase2-retrieval-mcp-generation.md`](../../docs/02-phase2-retrieval-mcp-generation.md).
