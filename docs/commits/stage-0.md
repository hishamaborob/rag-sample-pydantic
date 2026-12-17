# Commit message — Stage 0

Covers Turn 1 (planning context) and Stage 0 (scaffold). This is the first commit of the repo — nothing has been committed yet, so use this verbatim with `git commit -F docs/commits/stage-0.md` once `git init` has run.

```
feat: scaffold repo, shared contracts, local infra, and sample dataset

Stage 0 of the RAG sample project — establishes the project skeleton
every later stage builds on, with no feature logic yet.

- Add packages/contracts: Pydantic v2 models (DocumentRecord,
  ChunkRecord, AccessContext, RetrievalRequest, RetrievedChunk,
  Citation, RAGAnswer, EvalCase, FeedbackEvent) and Protocol interfaces
  (LLMProvider, EmbeddingProvider, Reranker, Chunker,
  DocumentRepository, ChunkRepository, VectorStore,
  FeedbackRepository), with a passing test suite
- Add infra/docker-compose.yml (DynamoDB Local, Qdrant, Prometheus,
  Grafana) with provisioned Grafana datasource/dashboard and a
  DynamoDB bootstrap script for the documents/chunks/feedback_events
  tables
- Add data/sample_docs/: an AcmeCorp policy & runbook knowledge base
  spanning public/hr/finance/engineering ACL roles, a duplicate vs.
  superseded PTO policy pair, exact codes (POL-FIN-409, ERR-VPN-712),
  and nested headings/tables for chunking tests
- Add docs/00-architecture.md (system/sequence diagrams, contracts
  reference, infra topology, design rationale) and CLAUDE.md (stack,
  layout, stage-gate protocol, engineering conventions)
- Add uv workspace config (pyproject.toml), .env.example, .gitignore

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>
```
