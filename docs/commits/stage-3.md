# Commit message — Stage 3

```
feat: golden-set evaluation, incremental re-indexing deletes, guardrails

Stage 3 (Phase 3A — Evaluation, Incremental Updates & Guardrails) of the
RAG sample project.

- Fix a real governance bug: superseded/duplicate documents were fully
  chunked, embedded, and searchable despite being flagged by Stage 1's
  auditor — nothing downstream ever acted on the classification.
  IngestionPipeline now only indexes status='active' documents, and
  clears previously-indexed chunks/vectors on an active -> superseded
  transition
- Add the 'deletes' half of incremental re-indexing: DocumentRepository
  gains list_all(); IngestionPipeline.prune_deleted() removes documents
  (and their chunks/vectors) whose source file no longer exists on disk,
  run automatically after every uv run ingest
- Refactor: move RetrievalClient (Protocol) into packages/contracts and
  McpRetrievalClient/connect_stdio into packages/providers, out of
  services/rag_api — eval_runner needs the same 'talk to
  mcp_retrieval_server over real MCP' capability without depending on
  rag_api's internals. Also consolidate the previously-duplicated
  PydanticAI Model factory (TestModel vs. Ollama-backed OpenAIChatModel)
  into providers.build_pydantic_ai_model, now shared by the
  query-rewrite agent, the rag_api orchestrator, and eval_runner's judges
- Add data/golden_set.jsonl: 52 EvalCase rows built from real chunk_ids
  in the live-ingested corpus, covering every document and role
- Add services/eval_runner: Recall@K / MRR (direct MCP calls, real
  question, no TestModel-dummy-argument detour) + RAG Triad — Context
  Relevance, Faithfulness, Answer Relevance — via three PydanticAI judge
  agents scoring rag_api's live HTTP /query responses, with optional
  Langfuse score logging (no-ops without credentials) and a CLI
  (uv run eval [--with-generation])
- Enable Langfuse for real: self-host it via infra/docker-compose.yml
  (langfuse-web/worker + dedicated postgres/clickhouse/redis/minio, 6
  containers, configured via the checked-in infra/langfuse.env), with
  LANGFUSE_INIT_* auto-provisioning a working org/project/user/API-key
  pair on first boot — .env.example's LANGFUSE_* vars now point at a
  real local instance instead of an empty Cloud placeholder. Along the
  way, found that the langfuse Python SDK's create_score() sends a
  payload shape this self-hosted version rejects ('expected object,
  received array'); LangfuseScoreLogger now posts directly to
  POST /api/public/scores over httpx instead, dropping the langfuse
  PyPI dependency entirely
- Add services/rag_api/rag_api/guardrails/: an input guardrail
  (regex-based prompt-injection detection, short-circuits before the
  agent/LLM is ever invoked) and an output guardrail (ACL defense-in-depth
  re-check on every retrieved chunk, strips and flags anything that
  shouldn't be visible to the caller's role — a safety net that should
  never trigger under correct operation, but did get tested against a
  deliberately mismatched chunk to prove it works)
- Add eval_runner's --limit N flag: runs N cases evenly spread across
  the golden set's documents/roles (not just the first N, which would
  all share a document) — a fast local sanity check instead of waiting
  on all 52 cases every time
- Add 40 new tests (93 total): pipeline governance/prune tests, metrics
  math, golden-set schema + case-selection checks, RAG Triad plumbing,
  EvalRunner unit tests (mocked rag_api via httpx.MockTransport) and a
  live integration test against real Qdrant, and guardrail unit +
  agent-level tests
- Add docs/03-phase3-eval-guardrails-observability.md (first half, plus
  a full run-and-verify-everything walkthrough) and docs/commits/stage-3.md

Verified end-to-end: real re-ingest excludes the superseded PTO draft
from retrieval; pruning a deleted file removes it from DynamoDB + Qdrant
live; uv run eval against the full 52-case golden set with real Ollama
embeddings scores Recall@10=0.981, MRR=0.800; a real prompt-injection
request against a running rag_api returns in 28ms with zero backend
calls, versus ~60s for a real generation call; a full eval run logged
104 scores to the self-hosted Langfuse instance, independently
confirmed present in its ClickHouse store.

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>
```
