# 04 — Refresher Cheatsheet

A dense, scannable recap of the whole project — for when you come back to this
in six months and need your memory jogged in five minutes, not fifty. For the
*why*, follow the links back into `docs/00-03-...md`; this file is the index
plus the stuff that's easy to forget.

## 1. The one-paragraph mental model

A user asks a question with a role (`public`/`employee`/`hr`/`finance`/
`engineering`). `rag_api`'s PydanticAI agent calls the `mcp_retrieval_server`
over MCP (stdio), which rewrites/decomposes the query, embeds it, runs a
hybrid dense+sparse search in Qdrant **with the role baked into the Qdrant
filter before the vector search runs** (pre-retrieval ACL, not post-filtering),
reranks with a local cross-encoder, and returns chunks. The agent generates a
structured `AgentAnswer` (validated by PydanticAI, `answer` field only),
`rag_api` turns that into citations + a `RAGAnswer`, with guardrails able to
short-circuit the whole thing before or after generation. Every stage's
timing lands in `RAGAnswer.latency_ms`; Prometheus/Grafana watch it in
aggregate; `/feedback` closes the loop into DynamoDB.

## 2. Bring everything up, in order

```bash
cd infra && docker compose up -d          # DynamoDB Local, Qdrant, Prometheus, Grafana, Langfuse (10 containers)
make bootstrap-dynamodb                    # creates documents/chunks/feedback_events tables — idempotent
make seed-prompts                          # creates the prompts in Langfuse (optional: without it, prompts come from code)
cd .. && uv run ingest                     # populates DynamoDB + Qdrant from data/sample_docs/ — idempotent, hash-diffed
uv run rag-api                             # spawns mcp_retrieval_server itself as a stdio subprocess
cd apps/web && npm install && npm run dev  # http://localhost:5173
```

If `docker compose ps` ever comes back empty and retrieval fails with a
`McpToolError` wrapping a Qdrant/DynamoDB `ConnectError` — not a model or
schema problem — it means the containers (and their volumes) are gone,
usually from `make reset` (`docker compose down -v`, genuinely destructive).
Redo lines 1-3 above; `uv run ingest` is safe to rerun any time, it only
re-writes documents whose content hash changed.

## 3. Stage-by-stage cheat sheet

**Stage 0 — scaffolding.** `packages/contracts` (Pydantic v2 models +
Protocols), `infra/docker-compose.yml`, DynamoDB bootstrap script, sample
dataset. Everything downstream depends on the contracts being right before
any service code exists — that's the point of "interfaces first."

**Stage 1 — data governance** (`docs/01-...md`). `services/ingestion_governance`:
loader, dedup/stale-version auditor, ACL tagger, three chunkers (`fixed`,
`structure_aware`, `sentence_window`), hash-diff incremental updates. Gotcha
found later (Stage 3): superseded/duplicate docs were still being indexed and
searchable despite being flagged — always check `DocumentStatus` before
indexing, not just before *surfacing* a doc.

**Stage 2 — retrieval, MCP & generation** (`docs/02-...md`). `services/mcp_retrieval_server`:
hybrid dense+sparse (RRF) search with **pre-retrieval** ACL payload filtering
in Qdrant, PydanticAI query rewriting, pluggable cross-encoder reranking.
`services/rag_api`: PydanticAI orchestrator agent, structured citations.
Gotcha: `TestModel()` invents dummy tool-call arguments instead of reading
the prompt — never assume a `TestModel`-backed agent's tool received
meaningful arguments.

**Stage 3 — eval, incremental re-indexing, guardrails** (`docs/03-...md` §1-9).
`services/eval_runner`: 50+ golden Q&A, Recall@K/MRR, RAG Triad (Faithfulness/
Answer Relevance/Context Relevance), Langfuse score logging. Incremental
deletes (hash-diff's other half). Input/output guardrails
(`services/rag_api/rag_api/guardrails/`). Gotcha: self-hosted Langfuse
rejects the `langfuse` SDK's `create_score()` payload shape — post to
`POST /api/public/scores` over `httpx` directly instead.

**Stage 4 — latency, monitoring, feedback** (`docs/03-...md` §10-17).
Query-level caching (`rag_api.caching.CachingRetrievalClient`, keyed by
role+query — always ACL-safe), per-stage `latency_ms` breakdown, opt-in
query-rewrite model routing (`OLLAMA_REWRITE_MODEL`, defaults to doing
nothing), Prometheus `/metrics` + Grafana dashboard, `/feedback` endpoint.
Two real failure modes found and documented, not glossed over:
- Routing the rewrite agent to `llama3.2` broke its structured `QueryPlan`
  output outright (§12) — model routing needs schema-compliance, not just a
  smaller/faster model.
- The *default* `qwen3:8b` occasionally emits `{"error": "..."}` instead of
  `{"answer": "..."}`, which used to 500 the whole request
  (`OutputRetriesExceeded`) — now caught and degraded gracefully to a
  flagged fallback answer (§17). This is the most important latent bug in
  the whole project: **any code trusting an LLM's structured output to
  always validate, even through PydanticAI's retries, is one bad model
  response away from a 500.** Always have a fallback path.
- Also found: the `<3s` e2e latency target is categorically unreachable on
  CPU-only 8B-model decoding (88s cold, generation dominating retrieval by
  two orders of magnitude) — documented honestly rather than redefining the
  target after the fact.

**Stage 5 — frontend & this doc.** `apps/web`: React 19 + TypeScript + Vite.
Role selector, free-text query, answer + numbered citation refs, a chunk
inspector (renders `Citation[]` — the chunks that made it into the answer,
which is all `RAGAnswer` exposes; there's no separate "show me every
candidate before reranking" endpoint), a latency waterfall (bars scaled
against `latency_ms.total_ms`), a guardrail-flag banner, and Yes/No feedback
wired to `/feedback`. `rag_api` gained `CORSMiddleware` (`CORS_ALLOWED_ORIGINS`
env var, defaults to the Vite dev server's origin) purely because the UI is a
separate-origin dev server — a same-origin deployment wouldn't need it.

Frontend testing, same two-tier pattern as the backend's `integration`
marker: `npm test` (Vitest + Testing Library, fetch mocked, no live
services, runs in CI) vs. `npm run test:e2e` (Playwright, drives a real
Chromium browser against the actually-running full stack — needs infra up,
`rag-api` running, `npm run dev` running). The e2e run is slow for a reason
worth remembering: real `qwen3:8b` generation with query decomposition can
take **well over two minutes**, not the ~30s Playwright defaults to —
`playwright.config.ts`'s `timeout: 240_000` exists because of a real timeout
hit live, not a guess.

## 4. API contract, at a glance

```
POST /query    {query, user_id, role, top_k?}  → RAGAnswer
POST /feedback {query, answer_id, helpful, user_id} → {feedback_id}
GET  /metrics  → Prometheus text exposition
```

```
RAGAnswer = {
  answer_id: str,                 # uuid4, generated once per answer_question call
  answer: str,
  citations: Citation[],          # doc_id, chunk_id, source_path, snippet
  guardrail_flags: str[],         # e.g. "prompt_injection", "generation_validation_failed"
  latency_ms: {input_guardrail_ms, retrieval_ms, generation_ms,
               agent_run_ms, output_guardrail_ms, citation_build_ms, total_ms}
}
```

`generation_ms` is `agent_run_ms - retrieval_ms_total` — an approximation,
not a direct measurement (no real span boundary exists between "model
thinking" and "waiting on a tool call" in PydanticAI's loop as wired here).

## 5. Where things live (quick index)

| Need to know about... | Look at |
|---|---|
| Any Pydantic model or Protocol | `packages/contracts/contracts/` |
| Concrete adapters (Ollama, DynamoDB, Qdrant, cache) | `packages/providers/providers/` |
| ACL filtering, chunking strategies | `services/ingestion_governance/`, `docs/01-...md` |
| Hybrid search, reranking, query rewriting | `services/mcp_retrieval_server/`, `docs/02-...md` |
| The agent's system prompt, tool wiring, guardrails | `services/rag_api/rag_api/agent.py`, `guardrails/` |
| Golden set, RAG Triad, Langfuse | `services/eval_runner/`, `docs/03-...md` §1-9 |
| Caching, latency, metrics, model routing, `/feedback` | `docs/03-...md` §10-17 |
| The UI | `apps/web/`, this file §3 |

## 6. Full verification, start to finish

```bash
# Backend
uv run ruff check . && uv run ruff format --check .
uv run mypy packages/contracts/contracts packages/providers/providers \
  services/ingestion_governance/ingestion_governance services/mcp_retrieval_server/mcp_retrieval_server \
  services/rag_api/rag_api services/eval_runner/eval_runner
uv run pytest -m "not integration" -q      # no Docker/Ollama needed
uv run pytest -m integration -q            # needs infra up

# Frontend
cd apps/web
npm run build        # tsc -b && vite build
npm test             # Vitest, no live services needed
npm run test:e2e     # Playwright, needs the full live stack (see §2) running first
```

Backend: **124 tests**, 53 source files, `ruff`/`mypy` clean. Frontend:
**8 Vitest tests** (3 files) + **2 Playwright e2e tests**, both verified
passing live against the real stack as of Stage 5 — one exercises the happy
path (grounded answer, citations, latency, Yes feedback), the other exercises
the input guardrail short-circuit (fast, no LLM call, so it doesn't hit the
e2e timeout the happy-path test needs).

## 7. The 13 pillars, mapped

Data governance (dedup/ACL/chunking) → Stage 1. Retrieval precision (hybrid
search, reranking, query rewriting) → Stage 2. Agent orchestration
(PydanticAI, MCP, structured citations) → Stage 2. Evaluation (golden set,
RAG Triad) → Stage 3. Guardrails (input/output, graceful degradation) →
Stage 3 + Stage 4's §17 fix. Observability (Langfuse scores, Prometheus,
Grafana) → Stage 3 + Stage 4. Latency engineering (caching, stage timing,
model routing) → Stage 4. User feedback loop → Stage 4 + Stage 5's UI.
Frontend/UX → Stage 5.
