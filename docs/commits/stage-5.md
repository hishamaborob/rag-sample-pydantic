# Commit message — Stage 5

```
feat: React/TS/Vite frontend, e2e smoke tests, refresher cheatsheet

Stage 5 (Frontend & Refresher) of the RAG sample project.

- Add apps/web: React 19 + TypeScript + Vite thin client against
  services/rag_api. Role selector (employee/hr/finance/engineering),
  free-text query form, answer view with numbered citation references,
  a retrieved-chunk inspector (renders Citation[] - the chunks that made
  it into the answer, since RAGAnswer doesn't separately expose
  pre-rerank candidates), a latency waterfall (bars scaled against
  latency_ms.total_ms), a guardrail-flag banner, and Yes/No feedback
  wired to POST /feedback
- src/api.ts: typed fetch wrappers for POST /query and POST /feedback,
  ApiError carrying the HTTP status. src/types.ts mirrors
  packages/contracts/contracts/models.py's RAGAnswer/Citation and
  rag_api/main.py's QueryRequest/FeedbackRequest by hand - the surface
  is small and stable enough that generating it would be overkill
- Add CORSMiddleware to rag_api (CORS_ALLOWED_ORIGINS env var, defaults
  to the Vite dev server's origin) - the only reason it's needed is the
  UI being a separate-origin dev server; a same-origin deployment
  wouldn't need it at all
- Frontend tests, same two-tier pattern as the backend's `integration`
  marker: Vitest + Testing Library (fetch mocked, no live services,
  8 tests across api.test.ts/App.test.tsx/LatencyWaterfall.test.tsx) vs.
  Playwright e2e (drives a real Chromium browser against the actually-
  running full stack - infra up, rag-api running, npm run dev running).
  The e2e config's 240s timeout is not a guess: a real run against
  CPU-only qwen3:8b with query decomposition genuinely took over two
  minutes once, well past Playwright's 30s default, and this was caught
  by actually running it live rather than assumed
- Add docs/04-refresher-cheatsheet.md: whole-project recap (bring-up
  order, stage-by-stage cheat sheet, API contract, file index, full
  verification commands, the 13 pillars mapped to where each landed) -
  written to be re-readable months later without re-deriving context
  from the four phase docs
- Update CLAUDE.md's status: all 6 stages (0-5) complete

Verified end-to-end against the live stack: npm run build (tsc -b +
vite build) clean, npm test 8/8 passing, npm run test:e2e 2/2 passing
live against real Qdrant + DynamoDB + Ollama (qwen3:8b) + the real
rag-api process - one test exercises the happy path (grounded answer,
citations, latency breakdown, Yes feedback persisted), the other
exercises the input-guardrail short-circuit (fast, no LLM call,
confirming it doesn't regress against the new UI). Backend suite
re-verified unaffected by the CORS middleware addition: ruff/mypy
clean, 95 passed + 8 deselected (not integration).

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>
```
