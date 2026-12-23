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
