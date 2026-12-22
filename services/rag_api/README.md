# services/rag_api

FastAPI + PydanticAI orchestrator agent. Connects to `services/mcp_retrieval_server` as a real MCP client (a separate OS process, stdio transport) — never imports storage adapters directly. Builds structured citations programmatically from whatever chunks the agent's tool calls actually retrieved.

```bash
uv run rag-api   # spawns mcp-retrieval-server itself; needs a running Ollama daemon for the real path
```

`POST /query` — `{"query": str, "user_id": str, "role": Role, "top_k"?: int}` → `RAGAnswer`.

Input guardrail (prompt-injection heuristics, short-circuits before the agent runs) and output guardrail (ACL defense-in-depth on citations) added in Stage 3 — see `rag_api/guardrails/`. Caching, tracing, `/metrics`, and `/feedback` land in Stage 4. See [`docs/02-phase2-retrieval-mcp-generation.md`](../../docs/02-phase2-retrieval-mcp-generation.md) and [`docs/03-phase3-eval-guardrails-observability.md`](../../docs/03-phase3-eval-guardrails-observability.md).
