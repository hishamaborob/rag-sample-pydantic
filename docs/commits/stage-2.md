# Commit message — Stage 2

```
feat: hybrid retrieval MCP server and PydanticAI orchestrator agent

Stage 2 (Phase 2 — Retrieval, MCP & Generation) of the RAG sample
project.

- Extend packages/contracts: SparseVector model, SparseEmbeddingProvider
  Protocol (asymmetric embed_documents/embed_query, matching BM25),
  VectorStore.upsert/search widened with optional sparse vector params
- Extend packages/providers: FastEmbedSparseEmbeddingProvider (BM25 via
  fastembed's Qdrant/bm25), CrossEncoderReranker
  (sentence-transformers), QdrantVectorStore rebuilt for named
  dense+sparse vectors with RRF fusion (Prefetch + FusionQuery) and
  pre-retrieval ACL filtering baked into the fused query
- Extend services/ingestion_governance: IngestionPipeline now also
  computes and upserts sparse vectors; required migrating (delete +
  re-ingest) the real `chunks` Qdrant collection to the new named-vector
  schema, which surfaced a real gap — the auditor only checks DynamoDB,
  so wiping Qdrant alone left it reporting false "unchanged" skips
- Add services/mcp_retrieval_server: HybridSearchEngine (merge/dedup
  across sub-queries, RRF-backed hybrid search, rerank against the
  primary query), a PydanticAI query-decomposition agent
  (output_type=QueryPlan, swappable TestModel/Ollama), RetrievalTools,
  and an MCP server (official `mcp` SDK) exposing search_knowledge_base,
  get_document_metadata, list_accessible_collections
- Add services/rag_api: a PydanticAI orchestrator agent whose only tool
  is search_knowledge_base, backed by a hand-wired MCP ClientSession
  (RetrievalClient Protocol) rather than pydantic_ai's native MCP
  toolset, to avoid an extra fastmcp dependency; structured citations
  built programmatically from retrieved chunks (never parsed from model
  text), resolved via a second real get_document_metadata call; a
  FastAPI POST /query endpoint
- Add 22 new tests (49 total across the repo): unit tests for hybrid
  merge/rerank logic, query decomposition, tool dedup/ACL-folder
  filtering, FastAPI request/response shape, plus integration tests
  against real Qdrant+DynamoDB (hybrid retrieval, ACL isolation under
  hybrid search, MCP transport wiring via in-memory streams, and a
  genuine cross-process test spawning mcp-retrieval-server as a
  subprocess from rag_api)
- Fix a real pytest footgun: two sibling services' `tests/` packages
  share the literal name "tests", which breaks both Python's import
  system and pytest's conftest-as-plugin loading if conftest.py is
  imported directly across service boundaries — removed __init__.py
  from all tests/ dirs and switched shared fakes to fixtures
- Add docs/02-phase2-retrieval-mcp-generation.md and docs/commits/stage-2.md

Verified end-to-end against live DynamoDB + Qdrant with offline
embeddings/reranker (no Ollama daemon): hybrid search surfaces the
exact-error-code chunk top of rerank, ACL isolation holds under hybrid
fusion, and a live smoke test across both services (same role, same
query) shows engineering retrieving the VPN runbook while finance
retrieves nothing relevant for that query but correctly finds the real
expense-policy passage for its own question.

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>
```
