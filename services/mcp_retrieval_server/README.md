# services/mcp_retrieval_server

Built in **Stage 2**. Will expose `search_knowledge_base`, `get_document_metadata`, and `list_accessible_collections` over MCP, with pre-retrieval ACL filtering, hybrid dense+sparse search, PydanticAI query rewriting, and a pluggable cross-encoder reranker.

See [`docs/02-phase2-retrieval-mcp-generation.md`](../../docs/02-phase2-retrieval-mcp-generation.md) once that stage lands.
