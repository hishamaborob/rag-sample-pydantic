# Commit message — Stage 1

```
feat: ingestion pipeline with ACL-aware chunking and dedup auditing

Stage 1 (Phase 1 — Data & Governance) of the RAG sample project.

- Add packages/providers: concrete adapters implementing the
  rag-contracts Protocols — OllamaEmbeddingProvider,
  FastEmbedEmbeddingProvider (offline, no-daemon default for tests),
  DynamoDbDocumentRepository/ChunkRepository, and QdrantVectorStore
  with pre-retrieval ACL filtering built into query_points(). Placed
  here (ahead of the original Stage 2 slot) because ingestion needs a
  real EmbeddingProvider to write vectors to Qdrant; Stage 2 reuses it
- Add services/ingestion_governance: Markdown+front-matter loader,
  sha256 hash-diff change detection, a DuplicateAuditor (hash-match
  skip, byte-identical duplicate detection, front-matter-driven
  superseded/stale status), ACL role resolution (front matter with a
  folder-based fallback), three pluggable chunkers (fixed,
  structure_aware, sentence_window) implementing the shared Chunker
  Protocol, an IngestionPipeline orchestrator depending only on
  contracts Protocols, and the `ingest` CLI wiring concrete adapters
- Add 27 tests: unit tests for hashing/loader/ACL-mapper/auditor/
  chunkers using in-memory fakes, plus a live integration suite
  (pytest -m integration) proving ACL isolation against real Qdrant —
  which caught and drove the fix of a real bug: "public" content was
  only visible to the literal "public" role instead of every role
- Add docs/01-phase1-data-governance.md and docs/commits/stage-1.md

Verified end-to-end against live DynamoDB Local + Qdrant: ingesting
data/sample_docs/ writes 11 documents / 53 chunks, a second run is a
true no-op (hash-diff skip on every document), and a live ACL query
for each of finance/engineering/public returns exactly the expected
document set.

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>
```
