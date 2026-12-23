# Stage 6 — Config Consolidation, Versioned Langfuse Prompts, Real Tracing

Stages 0-5 built the whole system end to end but left three pieces of real
debt behind, each named explicitly in CLAUDE.md's own "Current status"
paragraph or found by a direct grep across the codebase:

1. The same env-var reads (Ollama connection, DynamoDB connection,
   `USE_MOCK_LLM`) were copy-pasted across 4-5 files with no single source of
   truth — drift was only a matter of time (§1 below found a real instance
   already in production).
2. Every LLM prompt in the project (the orchestrator's system prompt, the
   query-rewrite system prompt, the 3 RAG-Triad judge prompts) is a literal
   Python string constant — changing one requires a code change and a
   redeploy, which defeats half the point of running a prompt-management
   tool like Langfuse at all.
3. Self-hosted Langfuse is only used for golden-set *scores* — no trace
   spans, no token usage, no cost tracking, exactly as CLAUDE.md said:
   *"Trace spans per stage ... and cost tracking are not yet wired."*

This stage closes all three, as three stage-gated checkpoints (6a → 6b → 6c),
each verified and stopped on independently, mirroring the Stage 0-5 rhythm.

## 1. Checkpoint 6a — Config consolidation

### 1.1 The duplication, found by grep, not guessed

```bash
grep -rn "os.environ.get(\"OLLAMA_BASE_URL\"" --include='*.py' packages services
```
turned up the same `os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")`
line in `rag_api/main.py`, `mcp_retrieval_server/server.py` (twice), and
`ingestion_governance/cli.py`. Same story for `OLLAMA_GENERATION_MODEL`,
`OLLAMA_EMBEDDING_MODEL`, the whole DynamoDB boto3-resource construction
block (`DYNAMODB_ENDPOINT_URL`/`AWS_REGION`/`AWS_ACCESS_KEY_ID`/
`AWS_SECRET_ACCESS_KEY`), and a `_use_mock()` helper reading `USE_MOCK_LLM`
that existed, verbatim, in three different files.

The grep also caught a real bug, not just style debt:
`ingestion_governance/cli.py` hardcoded its Qdrant collection name to the
literal string `"chunks"` instead of reading `QDRANT_COLLECTION` like every
other caller. Nobody had hit this yet because `"chunks"` is also the default
— but set `QDRANT_COLLECTION` to anything else and `uv run ingest` would
silently populate the wrong collection while `mcp_retrieval_server` searched
a different one. This is exactly the kind of drift that duplicated
"same default, repeated in N places" code invites, and exactly why it's worth
fixing before adding *more* config surface (prompts, tracing) on top of it.

### 1.2 `providers.Settings`

A single `pydantic_settings.BaseSettings` subclass,
`packages/providers/providers/settings.py`, now owns every one of these env
vars as a typed field (`ollama_base_url`, `ollama_generation_model`,
`use_mock_llm`, `dynamodb_endpoint_url`, `qdrant_collection`, ... — 23 fields
total, one per env var in `.env.example`). `pydantic-settings`'s default
behavior — an env var named like the field, uppercased — already matches
every key this project was reading by hand, so no field needed an explicit
alias.

Two derived helpers live alongside it:
- `effective_rewrite_model` (a property) replaces
  `mcp_retrieval_server/server.py`'s old `_rewrite_model_name()` — "use
  `OLLAMA_REWRITE_MODEL` if set, else fall back to the generation model."
- `cors_allowed_origins_list` (a property) replaces the inline
  `.split(",")`/`.strip()` that used to live directly in `rag_api/main.py`'s
  `create_app`.
- `build_dynamo_resource(settings)` is a plain function, not a method,
  because it builds a `boto3` resource (an I/O object), not a settings
  value — replaces the 3 duplicated boto3-resource-construction blocks.

`Settings` loads `.env` automatically (`env_file=".env"` in `model_config`,
repo-root-relative since every `uv run .../pytest` invocation in this
project runs from there) — the first version of this file deliberately
*didn't*, reasoning that no service had ever auto-loaded `.env` before (only
`infra/dynamodb/bootstrap_tables.py` did, via `python-dotenv`) and didn't
want to silently change what a running setup picks up. That reasoning was
wrong for this project's actual goal: `.env.example`'s whole premise
("Copy to .env and adjust") implied `.env` just works, and before this fix
it didn't — you still had to `export` every var by hand, which is the
opposite of "runs smoothly in either environment." Fixed by enabling
`env_file=".env"`, relying on pydantic-settings' own precedence order (init
args > real process env vars > `.env` file > the field defaults above) so
nothing about switching environments ever needs a code change:
- **Fresh clone, no `.env` at all:** the field defaults above make it run
  against local Ollama/DynamoDB-Local/Qdrant out of the box — the whole
  point of a zero-setup learning project.
- **Local dev with a `.env`:** copy `.env.example` → `.env`, edit values,
  restart — no `export`s needed.
- **A deployed/CI environment:** set real env vars (secrets manager,
  container orchestrator, CI config) with no `.env` file present at all —
  those win over both `.env` and the field defaults automatically.
- **Tests:** `monkeypatch.setenv`/explicit subprocess `env=` overrides
  (e.g. `test_cross_process_integration.py`'s `QDRANT_COLLECTION`
  override) are real process env vars too, so they always win regardless of
  whether the developer running the suite happens to have a local `.env`.

Also added `extra="ignore"` to `model_config`: `.env.example` documents a
few vars no `Settings` field reads at all (`QDRANT_API_KEY` — unused, since
local Qdrant runs unauthenticated; `PROMETHEUS_URL`/`GRAFANA_URL` — URLs for
a human to visit, not for any service to read). Without it, copying
`.env.example` verbatim to `.env` would fail `Settings()` construction
outright over vars that were never this class's problem — verified directly
(`extra_forbidden` from pydantic without it, confirmed by actually
constructing `Settings()` against a copy of `.env.example`).

Every call site (`rag_api/main.py`, `mcp_retrieval_server/server.py`,
`ingestion_governance/cli.py`'s `build_pipeline`, `eval_runner/cli.py`) now
builds one `Settings()` at process start and threads fields through, instead
of re-reading `os.environ.get(key, default)` inline. `services/rag_api/rag_api/main.py`'s
`create_app` also grew an optional `settings: Settings | None = None`
parameter (defaulting to `Settings()`) so tests that don't care about config
don't need to pass one.

**What deliberately did *not* move yet:** `eval_runner/langfuse_logger.py`
still reads `LANGFUSE_HOST`/`LANGFUSE_PUBLIC_KEY`/`LANGFUSE_SECRET_KEY` via
plain `os.environ.get`, even though `Settings` already has those three
fields. It's folded into the tracing work instead (§3), since that's where
Langfuse's config story gets touched again anyway — no reason to migrate it
twice.

### 1.3 Verification

```bash
# Zero leftover inline os.environ.get calls outside settings.py (and the
# one deliberately-deferred langfuse_logger.py — see above)
grep -rn "os\.environ" --include='*.py' packages services | grep -v /tests/

uv run ruff check .
uv run mypy packages/contracts/contracts packages/providers/providers \
  services/ingestion_governance/ingestion_governance services/mcp_retrieval_server/mcp_retrieval_server \
  services/rag_api/rag_api services/eval_runner/eval_runner
uv run pytest -m "not integration" -q     # 97 passed, 8 deselected
uv run pytest -m integration -q           # 8 passed
```

Also verified directly (not just inferred from pydantic-settings' docs):
copied `.env.example` to a real `.env`, confirmed `Settings()` reads it
(`ollama_generation_model`/`rag_api_port` matched the file) with no env vars
exported, then confirmed a real exported `OLLAMA_GENERATION_MODEL` still
overrides `.env`'s value, then removed the test `.env` (nothing should
assume one exists). Re-ran the full suite after both confirmed — no `.env`
exists in the repo during normal test runs, so this change is a no-op for
CI/the existing test suite and purely additive for local dev.

All green — **105 tests** total (103 → 105: `services/mcp_retrieval_server/tests/test_model_routing.py`,
which tested the old `_rewrite_model_name()` directly, was replaced by
`packages/providers/tests/test_settings.py` testing `Settings.effective_rewrite_model`
and `cors_allowed_origins_list`, a net +2).

Live re-verification (not just unit tests): ran `uv run ingest` for real
(12 documents processed against live DynamoDB Local + Qdrant), started
`rag-api` for real (which spawns `mcp-retrieval-server` as a subprocess),
sent a real `/query` request through the full stack (real Ollama `qwen3:8b`
generation, real retrieval, real citations — got back a correct, well-cited
PTO-policy answer), and confirmed `OPTIONS /query` still returns the right
`access-control-allow-origin` header from `settings.cors_allowed_origins_list`.
Nothing in the request/response shape or CORS behavior changed — this
checkpoint is pure deduplication, not a behavior change.

`apps/web/src` was swept for the same kind of duplication (API base URL,
role list) and found already clean — single source of truth in `api.ts`
(`BASE_URL`) and `types.ts` (`ROLES`) respectively. No frontend changes were
needed for this checkpoint.
