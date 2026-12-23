# apps/web

React + TypeScript + Vite thin client for `services/rag_api` (Stage 5).
Role selector, free-text query, answer + numbered citation references, a
retrieved-chunk inspector, a per-stage latency waterfall, a guardrail-flag
banner, and Yes/No feedback.

See [`docs/04-refresher-cheatsheet.md`](../../docs/04-refresher-cheatsheet.md)
for the full picture, and `../../.env.example` / `.env.example` here for
configuration (notably `CORS_ALLOWED_ORIGINS` on the backend and
`VITE_RAG_API_URL` here).

## Running it

```bash
npm install
npm run dev          # http://localhost:5173 — needs rag-api running on :8001
```

`rag-api` needs the full stack up first — see
`docs/04-refresher-cheatsheet.md` §2.

## Testing

```bash
npm test             # Vitest + Testing Library, fetch mocked — no live services needed
npm run test:e2e     # Playwright, drives a real browser against the live full stack
```

`test:e2e` needs: `infra/docker-compose.yml` up, the sample docs ingested,
`uv run rag-api` running, and this app's own `npm run dev` running. It's not
part of `npm test` and isn't run in CI by default — same reason the
backend's `integration`-marked pytest tests are opt-in.
