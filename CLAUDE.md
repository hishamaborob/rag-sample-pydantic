# CLAUDE.md

This file is persistent context for Claude Code when working in this repository. Read it at the start of every session before touching files. It encodes the project's execution protocol and engineering conventions — treat it as binding, not advisory.

## What this project is

A hands-on, learning-focused, production-grade **RAG (Retrieval-Augmented Generation) sample** built around 13 engineering pillars spanning data governance, retrieval precision, agent orchestration, evaluation, and observability. The authoritative requirements document is [`Project_Prompt.md`](./Project_Prompt.md) — this file summarizes and operationalizes it, but `Project_Prompt.md` is the source of truth if the two ever disagree.

The point of the project is for the user to *learn* each concept deeply, not just get working code. Every phase ships with a thorough Markdown doc under `docs/` written as a refresher the user can re-read later.

## Target tech stack (do not substitute without asking)

- **Backend & agents:** Python 3.12+, `uv`, FastAPI, Pydantic v2, PydanticAI (v2 patterns: typed `output_type`, `RunContext` dependency injection, MCP integration).
- **Local LLM runtime (default):** Ollama at `http://localhost:11434`, accessed only through a swappable `LLMProvider` adapter — never call Ollama directly from business logic.
  - Generation: `qwen3:8b` default; `qwen3:4b` on constrained machines; `qwen3:14b` when memory allows.
  - Embeddings: `embeddinggemma` (300M).
  - Reranking: local `sentence-transformers` cross-encoder, default `cross-encoder/ms-marco-MiniLM-L-6-v2` — independently swappable, not coupled to Ollama.
- **Tool boundary:** MCP Server (official `mcp` / FastMCP SDK, stdio/streamable-HTTP) exposing retrieval, document inspection, and index-status tools. The PydanticAI agent must never couple directly to storage internals — it only talks to the MCP server.
- **Storage & search:**
  - DynamoDB Local (`infra/docker-compose.yml`) + `boto3` behind a repository interface — manifests, content hashes, ACL rules, chunk metadata, feedback events.
  - Qdrant (local Docker) — HNSW vector index, pre-retrieval ACL payload filtering, dense + sparse/BM25 hybrid search.
- **Observability:**
  - Langfuse (OTel via Langfuse Python SDK) — trace spans per stage (query rewrite, retrieval, rerank, generation, guardrails), cost tracking, golden-set eval scores.
  - Prometheus + Grafana (provisioned dashboard + datasource in `infra/`) — latency histograms (<3s e2e target), per-stage latency, cache hit/miss, guardrail blocks, feedback acceptance rate.
- **Frontend:** React + TypeScript + Vite — role selector (`employee`/`hr`/`finance`/`engineering`), answer + inline citations, retrieved-chunk & latency waterfall inspector, Yes/No feedback.
- **Offline fallback:** Core tests and demos must run without a live Ollama daemon, via local `fastembed`/`sentence-transformers` embeddings/reranking and a deterministic mock LLM provider. External providers are optional, never required for tests.

## Target repository layout

```
packages/contracts/                    Shared Pydantic v2 models + storage/provider Protocol interfaces
packages/providers/                    Concrete adapters (Ollama/fastembed embeddings, DynamoDB, Qdrant) — built in Stage 1, ahead of plan, because ingestion needs a real EmbeddingProvider to write vectors
services/ingestion_governance/         Loader, dedup/stale-version auditor, ACL mapper, hash-diff updater, pluggable chunkers
services/mcp_retrieval_server/         MCP server: search_knowledge_base, get_document_metadata, list_accessible_collections
services/rag_api/                      FastAPI + PydanticAI orchestrator, guardrails, caching, tracing, /metrics, /feedback
services/eval_runner/                  Golden-set runner: Recall@K / MRR + RAG Triad, logs to Langfuse
apps/web/                              React + TS + Vite UI
infra/                                 docker-compose.yml (DynamoDB Local, Qdrant, Prometheus, Grafana, optional Langfuse/OTel) + Makefile
data/sample_docs/                      AcmeCorp Policies & Runbooks sample knowledge base
docs/
  00-architecture.md
  01-phase1-data-governance.md
  02-phase2-retrieval-mcp-generation.md
  03-phase3-eval-guardrails-observability.md
  04-refresher-cheatsheet.md
```

## Execution protocol — STRICT STAGE GATE (non-negotiable)

Work proceeds in **6 sequential turns, Stage 0 through Stage 5**. Exactly **one stage per turn**:

| Stage | Scope |
|---|---|
| Turn 1 (Planning) | Repo structure, interface contracts, docker-compose topology, confirm plan. **No application code.** |
| Stage 0 | Scaffold repo, `pyproject.toml`, `infra/docker-compose.yml`, `packages/contracts/`, DynamoDB bootstrap script, `data/sample_docs/`, `.env.example`, `docs/00-architecture.md`. |
| Stage 1 | Phase 1 — `services/ingestion_governance/` (auditor/dedup, ACL tagger, fixed/structure-aware/sentence-window chunkers, ingestion CLI), tests proving ACL isolation + chunking differences, `docs/01-phase1-data-governance.md`. |
| Stage 2 | Phase 2 — `services/mcp_retrieval_server/` (hybrid dense+sparse search w/ pre-retrieval ACL filters reusing `packages/providers`, PydanticAI query rewriting, pluggable reranker) + `services/rag_api/` PydanticAI agent wiring, structured citations, no-daemon tests, `docs/02-phase2-retrieval-mcp-generation.md`. |
| Stage 3 | Phase 3A — `services/eval_runner/` (50+ golden Q&A + RAG Triad + Langfuse logging), incremental re-indexing (hash-diff), input/output guardrails, first half of `docs/03-...md`. |
| Stage 4 | Phase 3B — latency caching, stage timing, model routing, Prometheus `/metrics` + Grafana dashboard, `/feedback` endpoint, complete `docs/03-...md`. |
| Stage 5 | `apps/web/` frontend, e2e smoke tests, `docs/04-refresher-cheatsheet.md`, final walkthrough. |

Rules:
1. **Never implement more than one stage in a single turn.** Finish the current stage's deliverables, give verification commands/checklist, write its doc, then **stop and wait for explicit user confirmation** before starting the next stage.
2. Keep architectural boundaries strict: chunkers, embedding models, vector stores, rerankers, LLMs, and guardrails must be swappable via Protocols/interfaces, never hard-wired.
3. Every phase gets a thorough, learning-oriented Markdown doc under `docs/` before moving on.
4. If the user's instructions in a given turn conflict with "one stage per turn," ask before expanding scope — don't silently do more.

## Engineering conventions

- **Python:** 3.12+, managed with `uv`. Full type hints everywhere; Pydantic v2 (`model_config`, `field_validator`, not v1-style `Config`/`validator`).
- **Interfaces first:** Define the `Protocol`/ABC in `packages/contracts/` before the concrete implementation. Services depend on the interface, never on a concrete adapter directly (e.g., `rag_api` depends on `LLMProvider`, not on an Ollama client).
- **PydanticAI:** use typed `output_type` for structured agent outputs; inject dependencies via `RunContext`, not globals/module-level singletons.
- **Testing:** `pytest`. Unit tests for pure logic, integration tests behind markers for anything needing Docker services. Core test suite must pass with no Ollama daemon running — mock providers live alongside real ones behind the same interface.
- **Docs:** one Markdown file per phase in `docs/`, written to teach the concept (not just changelog the diff) — include *why*, not just *what*.
- **Formatting/lint:** `ruff` (lint + format), type-check with `mypy` or `pyright` before calling a stage done.
- **Docker:** `infra/docker-compose.yml` is the single source for local services (DynamoDB Local, Qdrant, Prometheus, Grafana, optional Langfuse/OTel collector); `infra/Makefile` wraps common commands.
- **Secrets/config:** nothing hardcoded — `.env.example` documents every env var (Ollama endpoint/model names, service ports, etc.); real `.env` is gitignored.
- **Repo is not yet a git repository** as of project start — do not assume git history; ask before running `git init` or making commits.
- **Commit message per stage:** when a stage's deliverables are done (and whenever this file's status table is updated), write its commit message to `docs/commits/stage-N.md` as a fenced block, ready to use with `git commit -F docs/commits/stage-N.md`. Do this instead of actually committing unless explicitly asked to commit.

## Current status

Stage 0 and Stage 1 complete and verified (see `docs/commits/stage-0.md` and `docs/commits/stage-1.md`). `packages/providers` was introduced in Stage 1, ahead of the original Stage 2 placement, because ingestion needed a real `EmbeddingProvider`/`VectorStore` to write to Qdrant — Stage 2 reuses it rather than rebuilding it. Next action requires explicit user confirmation: **"Ready for Stage 2?"**
