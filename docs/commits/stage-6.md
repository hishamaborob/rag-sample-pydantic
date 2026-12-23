# Commit message — Stage 6

Built as three stage-gated checkpoints (6a config consolidation, 6b versioned
Langfuse prompts, 6c real tracing); this file grows one section per
checkpoint, same as `docs/05-stage6-config-prompts-tracing.md`.

## Checkpoint 6a — Config consolidation

```
refactor: consolidate duplicated env-var config into providers.Settings

Stage 6a (Config Consolidation) of the RAG sample project.

- Add packages/providers/providers/settings.py: a single
  pydantic_settings.BaseSettings subclass (Settings) owning every env
  var previously re-read independently in rag_api/main.py,
  mcp_retrieval_server/server.py, ingestion_governance/cli.py, and
  eval_runner/cli.py (OLLAMA_*, USE_MOCK_LLM, DynamoDB connection vars,
  QDRANT_*, RERANKER_MODEL, RAG_API_*, CORS_ALLOWED_ORIGINS,
  RETRIEVAL_CACHE_*, RAG_API_URL, LANGFUSE_* fields reserved for 6c) -
  23 fields total, defaults matching .env.example exactly
- Add Settings.effective_rewrite_model (replaces
  mcp_retrieval_server/server.py's old _rewrite_model_name()) and
  Settings.cors_allowed_origins_list (replaces an inline .split(",")
  in rag_api/main.py's create_app), plus build_dynamo_resource(settings)
  replacing the boto3 DynamoDB resource construction duplicated
  verbatim in 3 files
- Fix a real bug the duplication sweep found along the way:
  ingestion_governance/cli.py hardcoded its Qdrant collection name to
  the literal "chunks" instead of reading QDRANT_COLLECTION like every
  other caller - harmless today only because "chunks" is also the
  default
- Settings loads .env automatically (env_file=".env", repo-root-relative)
  with extra="ignore" (.env.example documents a few vars no field reads:
  QDRANT_API_KEY, PROMETHEUS_URL, GRAFANA_URL) - pydantic-settings'
  precedence (real env vars > .env file > field defaults) means a fresh
  clone with no .env still runs against local defaults, copying
  .env.example to .env and editing it needs no exports, and a deployed
  environment can just set real env vars with no .env file at all, all
  through the same unmodified Settings() call. Verified directly: copied
  .env.example to .env, confirmed Settings() picked it up with nothing
  exported, confirmed a real exported env var still overrides .env
- Update every call site (rag_api/main.py, mcp_retrieval_server/server.py,
  ingestion_governance/cli.py, eval_runner/cli.py) to build one
  Settings() at process start instead of scattered os.environ.get(...)
  calls; rag_api's create_app gained an optional settings parameter
  (defaults to Settings()) so existing tests don't need to pass one
- Replace services/mcp_retrieval_server/tests/test_model_routing.py
  (tested the old _rewrite_model_name() directly) with
  packages/providers/tests/test_settings.py, covering the same model-
  routing behavior plus cors_allowed_origins_list parsing

Deliberately left for 6c: eval_runner/langfuse_logger.py still reads
LANGFUSE_* via plain os.environ.get even though Settings already has
those fields - folded into the tracing checkpoint instead, since
that's where Langfuse's config story gets touched again anyway.

Verified against the live stack, not just unit tests: ruff/mypy clean,
105 tests passing (97 not-integration + 8 integration, up from 103 -
net +2 from the test_model_routing.py -> test_settings.py move), zero
leftover inline os.environ.get call sites outside settings.py and the
one deliberately-deferred langfuse_logger.py (grep-confirmed). Ran
`uv run ingest` for real (12 documents against live DynamoDB
Local + Qdrant), started rag-api for real (spawns mcp-retrieval-server
as a subprocess), and sent a real /query request through the full
stack (real Ollama qwen3:8b) - got back a correct, well-cited answer,
and confirmed OPTIONS /query still returns the right
access-control-allow-origin header from the new
cors_allowed_origins_list. Request/response shape and CORS behavior
unchanged - this checkpoint is pure deduplication.

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>
```

### 6a follow-up — review fixes

```
fix: make every setting take effect from .env, remove duplicate defaults

Second pass on Stage 6a. The first pass centralized env-var reads, but
several values still ignored the configuration.

- eval_runner: judge model uses the configured Ollama URL and model
  instead of always qwen3:8b on localhost
- ingest: --embedding-provider defaults to EMBEDDING_PROVIDER, so
  ingestion and search can't silently use different vector dimensions
- langfuse_logger: takes Settings, so keys in .env work
- LANGFUSE_HOST defaults to the self-hosted instance, matching
  .env.example, so keys without a host never send data to the cloud
- POST /query: top_k now reaches retrieval (1-50, default
  RETRIEVAL_TOP_K=5). It was accepted but ignored, so eval's top_k=10
  was generating from 5 chunks. Out-of-range values return 422
- QDRANT_API_KEY is passed to the Qdrant client
- Adapter constructors no longer carry their own defaults; Settings is
  the only copy and a missing argument is an error
- New settings: RETRIEVAL_TOP_K, MAX_CITATIONS,
  GENERATION_OUTPUT_RETRIES, OLLAMA_EMBEDDING_TIMEOUT_SECONDS,
  EVAL_HTTP_TIMEOUT_SECONDS, LANGFUSE_TIMEOUT_SECONDS
- EMBEDDING_PROVIDER accepts only "ollama" or "offline"
- bootstrap_tables.py uses Settings; drop python-dotenv, and drop
  boto3 from mcp_retrieval_server, which no longer imports it
- Tests ignore the developer's .env, and a new test keeps
  .env.example and the Settings defaults in sync

Verified: ruff and mypy clean, 116 tests passing (108 + 8 integration),
unit suite also passing with a deliberately conflicting .env.
Live run configured only by .env: /query with top_k=10 and
MAX_CITATIONS=8 returned 8 citations, eval --with-generation scored a
case. Langfuse wasn't running, so score delivery was not re-tested.

Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>
```

## Checkpoint 6b — Versioned Langfuse prompts

```
feat: versioned prompts from Langfuse with fallback to code

Stage 6b of the RAG sample project. All five LLM prompts (orchestrator,
query rewrite, three RAG Triad judges) can be edited, versioned and
rolled back in Langfuse without a deploy or restart.

- contracts: Prompt (name + text shipped with the code) and the
  PromptProvider protocol
- providers: LangfusePromptProvider, StaticPromptProvider (tests, or no
  Langfuse keys) and build_prompt_provider
- Agents resolve their system prompt on every run via
  @agent.system_prompt instead of fixing it at startup
- Missing prompt, bad keys or an unreachable server fall back to the
  text in code; cached prompts keep working through an outage
- infra/seed_langfuse_prompts.py and `make seed-prompts`: create missing
  prompts, never overwrite existing ones
- New settings: LANGFUSE_PROMPT_LABEL, LANGFUSE_PROMPT_CACHE_TTL_SECONDS,
  LANGFUSE_PROMPT_TIMEOUT_SECONDS
- Add langfuse 5.x, tested against the pinned 3.225.1 server. Tracing
  stays off until 6c

Verified: ruff and mypy clean, 124 tests passing (116 + 8 integration).
Live: edited the orchestrator prompt while rag-api was running, saw the
answer change without a restart, then rolled back.

Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>
```

## Checkpoint 6c — Tracing and token/cost tracking

```
feat: trace every query to Langfuse across both processes

Stage 6c of the RAG sample project, completing Stage 6. Each /query is
one trace covering guardrails, model calls, the MCP boundary, query
rewrite, retrieval, rerank and citations, with token counts.

- providers/tracing.py: OpenTelemetry export to Langfuse. Does nothing
  without keys
- PydanticAI instrumentation for agent runs, model calls and tool calls;
  own spans for the remaining stages
- Trace context crosses stdio through the MCP SDK, so the planned
  trace_context contract field was not needed
- answer_id is now the trace ID, and eval scores attach to that trace
  instead of the golden case ID
- Traces record the prompt version used and whether the cache was hit
- Sampler drops traces started by FastAPI and MCP handshakes
- Flush on shutdown, since SIGTERM skips atexit handlers
- New setting LANGFUSE_TRACE_CONTENT: false keeps text out of traces

Verified: ruff and mypy clean, 135 tests passing (127 + 8 integration).
Live with qwen3:8b: one connected trace per query, five eval scores on
the right trace, no effect on queries when Langfuse is unreachable.

Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>
```

## Follow-up — Eval score traces and README

```
fix: show retrieval-only eval scores in Langfuse, rewrite README

- Each eval case gets its own eval_case trace. Retrieval-only scores were
  stored under the case ID, which has no trace, so Langfuse never listed
  them
- Judge model calls are now traced too, inside that trace
- README: description, quick start, and a walkthrough with commands and
  expected results for each feature and observability tool

Verified: ruff and mypy clean, 136 tests passing (128 + 8 integration).
Live: scores listed in Langfuse with and without --with-generation.

Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>
```
