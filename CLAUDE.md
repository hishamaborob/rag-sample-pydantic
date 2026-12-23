# CLAUDE.md

This file is persistent context for Claude Code when working in this repository. Read it at the start of every session before touching files. It encodes the project's execution protocol and engineering conventions — treat it as binding, not advisory.

## What this project is

A hands-on, learning-focused, production-grade **RAG (Retrieval-Augmented Generation) sample** built around 13 engineering pillars spanning data governance, retrieval precision, agent orchestration, evaluation, and observability. The authoritative requirements document is [`Project_Prompt.md`](./Project_Prompt.md) — this file summarizes and operationalizes it, but `Project_Prompt.md` is the source of truth if the two ever disagree.

The point of the project is for the user to *learn* each concept deeply, not just get working code. Every phase ships with a thorough Markdown doc under `docs/` written as a refresher the user can re-read later.

## Target tech stack (do not substitute without asking)

- **Backend & agents:** Python 3.12+, `uv`, FastAPI, Pydantic v2, PydanticAI (v2 patterns: typed `output_type`, `RunContext` dependency injection, MCP integration).
- **Local LLM runtime (default):** Ollama at `http://localhost:11434`, accessed only through a swappable adapter — never call Ollama directly from business logic. For agentic flows (query rewriting, generation) the swap point is PydanticAI's own `Model` abstraction (`TestModel` for tests vs. an Ollama-backed `OpenAIChatModel` for real, via Ollama's `/v1` OpenAI-compatible endpoint); `contracts.LLMProvider` remains defined for any future non-agentic direct-generate call site. See `docs/02-phase2-retrieval-mcp-generation.md` §6 for why both exist.
  - Generation: `qwen3:8b` default; `qwen3:4b` on constrained machines; `qwen3:14b` when memory allows.
  - Embeddings: `embeddinggemma` (300M).
  - Reranking: local `sentence-transformers` cross-encoder, default `cross-encoder/ms-marco-MiniLM-L-6-v2` — independently swappable, not coupled to Ollama.
- **Tool boundary:** MCP Server (official `mcp` / FastMCP SDK, stdio/streamable-HTTP) exposing retrieval, document inspection, and index-status tools. The PydanticAI agent must never couple directly to storage internals — it only talks to the MCP server.
- **Storage & search:**
  - DynamoDB Local (`infra/docker-compose.yml`) + `boto3` behind a repository interface — manifests, content hashes, ACL rules, chunk metadata, feedback events.
  - Qdrant (local Docker) — HNSW vector index, pre-retrieval ACL payload filtering, dense + sparse/BM25 hybrid search.
- **Observability:**
  - Langfuse — **self-hosted by default** via `infra/docker-compose.yml` (web/worker + its own Postgres/ClickHouse/Redis/MinIO, 6 containers), auto-provisioned on first boot (`infra/langfuse.env`'s `LANGFUSE_INIT_*`) so `.env.example`'s `LANGFUSE_PUBLIC_KEY`/`SECRET_KEY` work immediately, no manual sign-up. `eval_runner`'s score logging posts directly to `POST /api/public/scores` over `httpx`, not the `langfuse` SDK's `create_score()` — that method sends a payload shape this self-hosted version rejects; see `docs/03-...md` §6 for the repro. Every `/query` is traced per stage across both processes with token usage (Stage 6c, `providers/tracing.py`); cost shows $0 until a price for the model is added in Langfuse.
  - Prometheus + Grafana (provisioned dashboard + datasource in `infra/`) — latency histograms (<3s e2e target), per-stage latency, cache hit/miss, guardrail blocks, feedback acceptance rate.
- **Frontend:** React + TypeScript + Vite — role selector (`employee`/`hr`/`finance`/`engineering`), answer + inline citations, retrieved-chunk & latency waterfall inspector, Yes/No feedback.
- **Offline fallback:** Core tests and demos must run without a live Ollama daemon, via local `fastembed`/`sentence-transformers` embeddings/reranking and a deterministic mock LLM provider. External providers are optional, never required for tests.

## Target repository layout

```
packages/contracts/                    Shared Pydantic v2 models + storage/provider Protocol interfaces
packages/providers/                    Concrete adapters (Ollama/fastembed embeddings, DynamoDB, Qdrant) — built in Stage 1, ahead of plan, because ingestion needs a real EmbeddingProvider to write vectors
services/ingestion_governance/         Loader, dedup/stale-version auditor, ACL mapper, hash-diff updater, pluggable chunkers
services/mcp_retrieval_server/         MCP server: search_knowledge_base, get_document_metadata, list_accessible_collections — hybrid dense+sparse search, query decomposition, reranking
services/rag_api/                      FastAPI + PydanticAI orchestrator (Stage 2) + input/output guardrails (Stage 3) — caching/tracing/metrics/feedback land Stage 4
services/eval_runner/                  Golden-set runner (Stage 3): Recall@K / MRR direct vs. mcp_retrieval_server, RAG Triad vs. rag_api HTTP, optional Langfuse logging
apps/web/                              React + TS + Vite UI
infra/                                 docker-compose.yml (DynamoDB Local, Qdrant, Prometheus, Grafana, self-hosted Langfuse — 10 containers total) + Makefile + langfuse.env
data/sample_docs/                      AcmeCorp Policies & Runbooks sample knowledge base
docs/
  00-architecture.md
  01-phase1-data-governance.md
  02-phase2-retrieval-mcp-generation.md
  03-phase3-eval-guardrails-observability.md
  04-refresher-cheatsheet.md
  05-stage6-config-prompts-tracing.md
```

## Execution protocol — STRICT STAGE GATE (non-negotiable)

Work proceeds in **6 sequential turns, Stage 0 through Stage 5**, with a Stage 6 tech-debt pass added once all 6 were complete (itself stage-gated into 6a/6b/6c — see the table below). Exactly **one stage (or sub-checkpoint) per turn**:

| Stage | Scope |
|---|---|
| Turn 1 (Planning) | Repo structure, interface contracts, docker-compose topology, confirm plan. **No application code.** |
| Stage 0 | Scaffold repo, `pyproject.toml`, `infra/docker-compose.yml`, `packages/contracts/`, DynamoDB bootstrap script, `data/sample_docs/`, `.env.example`, `docs/00-architecture.md`. |
| Stage 1 | Phase 1 — `services/ingestion_governance/` (auditor/dedup, ACL tagger, fixed/structure-aware/sentence-window chunkers, ingestion CLI), tests proving ACL isolation + chunking differences, `docs/01-phase1-data-governance.md`. |
| Stage 2 | Phase 2 — `services/mcp_retrieval_server/` (hybrid dense+sparse search w/ pre-retrieval ACL filters reusing `packages/providers`, PydanticAI query rewriting, pluggable reranker) + `services/rag_api/` PydanticAI agent wiring, structured citations, no-daemon tests, `docs/02-phase2-retrieval-mcp-generation.md`. |
| Stage 3 | Phase 3A — `services/eval_runner/` (50+ golden Q&A + RAG Triad + Langfuse logging), incremental re-indexing (hash-diff), input/output guardrails, first half of `docs/03-...md`. |
| Stage 4 | Phase 3B — latency caching, stage timing, model routing, Prometheus `/metrics` + Grafana dashboard, `/feedback` endpoint, complete `docs/03-...md`. |
| Stage 5 | `apps/web/` frontend, e2e smoke tests, `docs/04-refresher-cheatsheet.md`, final walkthrough. |
| Stage 6 | Tech-debt pass, stage-gated as 6a/6b/6c: (a) consolidate duplicated env-var config into `providers.Settings`, (b) move every hand-written LLM prompt to versioned Langfuse prompts with an offline fallback, (c) real Langfuse trace spans + cost/usage tracking across both processes. `docs/05-stage6-config-prompts-tracing.md`. |

Rules:
1. **Never implement more than one stage in a single turn.** Finish the current stage's deliverables, give verification commands/checklist, write its doc, then **stop and wait for explicit user confirmation** before starting the next stage.
2. Keep architectural boundaries strict: chunkers, embedding models, vector stores, rerankers, LLMs, and guardrails must be swappable via Protocols/interfaces, never hard-wired.
3. Every phase gets a thorough, learning-oriented Markdown doc under `docs/` before moving on.
4. If the user's instructions in a given turn conflict with "one stage per turn," ask before expanding scope — don't silently do more.

## Engineering conventions

- **Python:** 3.12+, managed with `uv`. Full type hints everywhere; Pydantic v2 (`model_config`, `field_validator`, not v1-style `Config`/`validator`).
- **Interfaces first:** Define the `Protocol`/ABC in `packages/contracts/` before the concrete implementation. Services depend on the interface, never on a concrete adapter directly (e.g., `rag_api`'s agent depends on the `RetrievalClient` Protocol, not on `mcp.ClientSession`; `QdrantVectorStore`/DynamoDB adapters are never imported outside `packages/providers` and the one CLI/server module that wires them).
- **PydanticAI:** use typed `output_type` for structured agent outputs; inject dependencies via `RunContext`, not globals/module-level singletons. Model is swappable per agent: `TestModel()` for deterministic tests, Ollama via `OpenAIChatModel` for real — but `TestModel` invents dummy tool-call arguments rather than reading the prompt, so any code a `TestModel`-backed agent's tool touches must not assume its arguments are meaningful (see `docs/02-...md` §2 for where this bit us).
- **Testing:** `pytest`, `--import-mode=importlib`. Unit tests for pure logic, integration tests behind the `integration` marker for anything needing Docker services or a real subprocess. Core test suite must pass with no Ollama daemon running — mock/offline providers live alongside real ones behind the same interface. **Do not add `__init__.py` to any `tests/` directory** — multiple services each have one named `tests`, and Python's import system (and pytest's conftest-as-plugin loading) only tolerates one top-level package by that name; a `from .conftest import X` in one service's tests will silently resolve against a *different* service's `tests` package. Instead, put fakes in `conftest.py` and expose them as fixtures (name the fixture like the class it returns, e.g. a fixture literally called `FakeDocumentRepository`, so call sites read the same as a direct import would).
- **Docs:** one Markdown file per phase in `docs/`, written to teach the concept (not just changelog the diff) — include *why*, not just *what*.
- **Formatting/lint:** `ruff` (lint + format), type-check with `mypy` or `pyright` before calling a stage done.
- **Docker:** `infra/docker-compose.yml` is the single source for local services (DynamoDB Local, Qdrant, Prometheus, Grafana, self-hosted Langfuse + its Postgres/ClickHouse/Redis/MinIO); `infra/Makefile` wraps common commands.
- **Secrets/config:** nothing hardcoded in application code — `.env.example` documents every env var (Ollama endpoint/model names, service ports, etc.); real `.env` is gitignored. `infra/langfuse.env` is the one exception to ".env-pattern files are gitignored": it's checked in deliberately (generated-but-fixed secrets for a localhost-only container stack — same reasoning as DynamoDB Local's hardcoded `"local"/"local"` credentials, there's nothing to protect).
- **Repo is not yet a git repository** as of project start — do not assume git history; ask before running `git init` or making commits.
- **Commit message per stage:** when a stage's deliverables are done (and whenever this file's status table is updated), write its commit message to `docs/commits/stage-N.md` as a fenced block, ready to use with `git commit -F docs/commits/stage-N.md`. Do this instead of actually committing unless explicitly asked to commit.

## Current status

Stages 0-5 complete and verified (see `docs/commits/stage-{0,1,2,3,4,5}.md`). `packages/providers` keeps absorbing shared adapters each stage needs (embeddings/storage/reranker in Stage 1-2; `McpRetrievalClient`/`connect_stdio` and the `build_pydantic_ai_model` factory moved in from `rag_api` in Stage 3 once `eval_runner` needed them too — see `docs/03-...md` §8; `InMemoryTTLCache` and `DynamoDbFeedbackRepository` added in Stage 4). `contracts.LLMProvider` remains defined but unused — PydanticAI's own `Model` swapping covers the agentic flows instead (see `docs/02-...md` §6). Stage 3 also found and fixed a real governance bug: superseded/duplicate documents were being fully indexed and searchable despite being flagged — see `docs/03-...md` §1. Stage 4 added query-level caching (`rag_api.caching.CachingRetrievalClient`, keyed by role+query so it's always ACL-safe), per-stage latency breakdown in `RAGAnswer.latency_ms`, opt-in query-rewrite model routing (`OLLAMA_REWRITE_MODEL`), a real Prometheus `/metrics` endpoint + populated Grafana dashboard, and a `/feedback` endpoint — see `docs/03-...md` §10-16, including a real verified failure mode where routing the query-rewrite agent to an incompatible small model (`llama3.2`) broke its structured `QueryPlan` output (§12). A post-Stage-4 fix (still inside the Stage 4 commit, `ea42cf2`) hardened `rag_api` against the default generation model itself occasionally violating the `AgentAnswer` schema (e.g. responding with an `error` field instead of `answer`) — previously an unhandled `500` (`OutputRetriesExceeded`), now a graceful fallback flagged `guardrail_flags: ["generation_validation_failed"]`, backed by a new `rag_generation_failures_total` metric and a deterministic `FunctionModel`-based regression test — see `docs/03-...md` §17. Stage 5 added `apps/web/` (React 19 + TypeScript + Vite): role selector, answer + numbered citation refs, a retrieved-chunk inspector, a per-stage latency waterfall, a guardrail-flag banner, and Yes/No feedback wired to `/feedback` — `rag_api` gained `CORSMiddleware` (`CORS_ALLOWED_ORIGINS`) purely for the separate-origin dev server. Frontend tests: 8 Vitest unit/component tests (no live services) + 2 Playwright e2e smoke tests, both verified passing live against the real running stack (`playwright.config.ts`'s 240s timeout is real — query decomposition + CPU-only `qwen3:8b` generation genuinely took over two minutes once). `docs/04-refresher-cheatsheet.md` written as the whole-project recap. All 6 stages (0-5) now complete — see `docs/commits/stage-{0,1,2,3,4,5}.md`. Stage 6 (tech-debt pass) checkpoint 6a consolidated every duplicated env-var read (`OLLAMA_*`, DynamoDB connection vars, `USE_MOCK_LLM`, etc. — previously re-read independently in `rag_api/main.py`, `mcp_retrieval_server/server.py`, `ingestion_governance/cli.py`, `eval_runner/cli.py`) into one `providers.Settings` (`pydantic_settings.BaseSettings`), catching a real bug along the way (`ingestion_governance/cli.py` hardcoded its Qdrant collection name instead of reading `QDRANT_COLLECTION`) — see `docs/05-stage6-config-prompts-tracing.md` §1. A follow-up review made every setting actually take effect from `.env` (eval judge model, `ingest` embedding provider, Langfuse keys, `/query`'s `top_k`) and removed the adapters' own default values: `Settings` holds the only copy, and tests pass `_env_file=None` — see §1.2.1. When adding a setting, add it to `.env.example` too (a test enforces this). Checkpoint 6b moved all five LLM prompts to Langfuse (`contracts.PromptProvider`; `make seed-prompts` creates them), resolved on every agent run via `@agent.system_prompt` so edits apply without a restart, and falling back to the text in code when Langfuse is unavailable or unconfigured — see §2. New prompts: define a `contracts.Prompt` next to the agent and add it to `infra/seed_langfuse_prompts.py`. Checkpoint 6c sends one trace per `/query` to Langfuse, covering both processes (`providers/tracing.py`; the MCP SDK propagates trace context itself), with token counts and prompt versions. `answer_id` is the trace ID, and eval scores attach to it, or to the case's own `eval_case` trace in retrieval-only runs — see §3. Services create spans with the plain `opentelemetry` API only; tests use the root `conftest.py`'s `record_spans` fixture. Traces contain retrieved text regardless of role unless `LANGFUSE_TRACE_CONTENT=false`. Stage 6 is complete.
