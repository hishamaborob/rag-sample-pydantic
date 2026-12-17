# services/mcp_retrieval_server

MCP server exposing `search_knowledge_base`, `get_document_metadata`, and `list_accessible_collections` — hybrid dense+sparse search (RRF fusion) with pre-retrieval ACL filtering, PydanticAI query decomposition, and cross-encoder reranking.

```bash
uv run mcp-retrieval-server                       # real Ollama path (needs a daemon)
USE_MOCK_LLM=true EMBEDDING_PROVIDER=offline uv run mcp-retrieval-server   # no-daemon path
```

Depends on `rag-contracts` Protocols and `rag-providers` adapters, and on the official `mcp` SDK for the server transport. See [`docs/02-phase2-retrieval-mcp-generation.md`](../../docs/02-phase2-retrieval-mcp-generation.md) for the design, and [`docs/00-architecture.md`](../../docs/00-architecture.md) for how this fits the rest of the system.
