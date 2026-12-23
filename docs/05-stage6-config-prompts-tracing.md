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
`use_mock_llm`, `dynamodb_endpoint_url`, `qdrant_collection`, ... — one per
env var in `.env.example`, enforced by a test, see §1.3). `pydantic-settings`'s default
behavior — an env var named like the field, uppercased — already matches
every key this project was reading by hand, so no field needed an explicit
alias.

A few derived helpers live alongside it:
- `effective_rewrite_model` (a property) replaces
  `mcp_retrieval_server/server.py`'s old `_rewrite_model_name()` — "use
  `OLLAMA_REWRITE_MODEL` if set, else fall back to the generation model."
- `cors_allowed_origins_list` (a property) replaces the inline
  `.split(",")`/`.strip()` that used to live directly in `rag_api/main.py`'s
  `create_app`.
- `build_dynamo_resource(settings)` is a plain function, not a method,
  because it builds a `boto3` resource (an I/O object), not a settings
  value — replaces the 3 duplicated boto3-resource-construction blocks.
  `build_qdrant_client` and `build_embedding_provider` do the same for the
  client and embedder that ingestion and search must build identically.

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

`extra="ignore"` is there because `.env.example` also documents
`PROMETHEUS_URL`/`GRAFANA_URL`, which are for a human to visit and not for
any service to read. Without it, copying `.env.example` to `.env` would make
`Settings()` fail on them.

Every call site (`rag_api/main.py`, `mcp_retrieval_server/server.py`,
`ingestion_governance/cli.py`'s `build_pipeline`, `eval_runner/cli.py`) now
builds one `Settings()` at process start and threads fields through, instead
of re-reading `os.environ.get(key, default)` inline. `services/rag_api/rag_api/main.py`'s
`create_app` also grew an optional `settings: Settings | None = None`
parameter (defaulting to `Settings()`) so tests that don't care about config
don't need to pass one.

### 1.2.1 What a second review found

The first version of this checkpoint passed every test and still wasn't
done. Centralizing the *reads* is not the same as making the config take
effect, and these gaps were all invisible while every value was the default:

| Gap | Consequence | Fix |
|---|---|---|
| Eval's judge model was built with only `use_mock` | Judges always used `qwen3:8b` on localhost, whatever was configured | Pass URL and model from `Settings` |
| `ingest --embedding-provider` defaulted to `ollama` | `EMBEDDING_PROVIDER=offline` gave 768-dim ingestion and 384-dim search | Flag defaults to the setting |
| `langfuse_logger.py` read `os.environ` | Keys in `.env` were ignored | Takes `Settings` |
| Langfuse host defaulted to the cloud | Keys without a host would send scores off the machine | Defaults to the self-hosted instance |
| `/query` accepted `top_k` but always retrieved 5 | Eval asked for 10 and scored answers built from 5 | Request value is used, else `RETRIEVAL_TOP_K` |
| `QDRANT_API_KEY` was documented but unused | A secured Qdrant couldn't be used | Passed to the client |
| Tests read the developer's `.env` | A customised `.env` broke the suite | Tests pass `_env_file=None` |

**The lesson: a default argument is a hidden second copy of your config.**
The judge bug happened because `build_pydantic_ai_model` had its own default
URL and model, so forgetting to pass them looked fine. Those adapter defaults
are gone. The arguments are required, and forgetting one is now an error.

`MAX_CITATIONS`, `GENERATION_OUTPUT_RETRIES` and the timeouts are settings
too. Constants internal to one algorithm, such as the hybrid-search
over-fetch multipliers, stay next to the code they tune: they don't vary by
environment.

Raising `top_k` gives the model more context, but the RAG Triad judges only
see the returned citations, so `MAX_CITATIONS` still limits what they score.
Generation scores from before this fix aren't comparable with later ones.

### 1.3 Verification

```bash
# Only settings.py's docstring, the PydanticAI banner flag, and the
# subprocess environment copy in mcp_client.py should remain
grep -rnE "os\.environ|getenv" --include='*.py' packages services infra | grep -v /tests/

uv run ruff check .
uv run mypy packages/contracts/contracts packages/providers/providers \
  services/ingestion_governance/ingestion_governance services/mcp_retrieval_server/mcp_retrieval_server \
  services/rag_api/rag_api services/eval_runner/eval_runner
uv run pytest -m "not integration" -q     # 108 passed
uv run pytest -m integration -q           # 8 passed
```

`test_settings.py` keeps `.env.example` honest: it fails if a setting isn't
documented there, if an entry there has no setting, or if a value differs
from the code default. The two Langfuse keys are the deliberate exception:
they're unset in code, so nothing is logged until you provide them.

Also run live with everything configured from a temporary `.env` (API on port
8011, `MAX_CITATIONS=8`, nothing exported): `ingest`, `rag-api` and
`eval --with-generation` all picked it up. A `/query` with `top_k: 10` returned
8 citations, which the old hardcoded limits of 5 made impossible. The Langfuse
logger was enabled from the file and targeted localhost. Langfuse itself wasn't
running, so scores actually arriving there was not re-tested.

`apps/web/src` was swept for the same kind of duplication (API base URL,
role list) and found already clean — single source of truth in `api.ts`
(`BASE_URL`) and `types.ts` (`ROLES`) respectively. No frontend changes were
needed for this checkpoint.

## 2. Checkpoint 6b — Versioned Langfuse prompts

### 2.1 Why take prompts out of the code

A prompt behaves like code (one word can break structured output) but gets
edited like content: often, by trial and error, sometimes by people who don't
deploy. Keeping it only in Python means every wording change needs a release,
and nobody can say which wording produced yesterday's answers.

Langfuse stores each prompt as a series of immutable, numbered **versions**
plus movable **labels**. The app never asks for "version 3". It asks for
"whatever `production` points to". Shipping a prompt means moving the label
forward, and rolling back means moving it back.

| Prompt | Used by |
|---|---|
| `rag-orchestrator-system` | `rag_api/agent.py` |
| `query-rewrite-system` | `mcp_retrieval_server/retrieval/query_rewriter.py` |
| `rag-triad-context-relevance`, `rag-triad-faithfulness`, `rag-triad-answer-relevance` | `eval_runner/rag_triad.py` |

The input guardrail's patterns stay in code. They're regexes, not prompts, and
a security control shouldn't be editable from a web UI.

### 2.2 How it fits together

- `contracts.Prompt` is a name plus the text that ships with the code.
- `contracts.PromptProvider` turns a `Prompt` into the text to use now.
- `LangfusePromptProvider` asks Langfuse. `StaticPromptProvider` returns the
  text in code. `build_prompt_provider(settings)` picks the static one when no
  Langfuse keys are set, so tests and offline runs never touch the network.

**The easy mistake is fetching the prompt at startup.** `Agent(system_prompt=text)`
freezes the text for the life of the process, so edits in Langfuse would do
nothing until a restart. The agents register a function with
`@agent.system_prompt` instead, which PydanticAI calls on every run.
`test_system_prompt_is_resolved_on_every_run` guards this.

### 2.3 Caching and failure

Fetching on every request would add a network call each time, so the SDK caches
for `LANGFUSE_PROMPT_CACHE_TTL_SECONDS` (60). After that it serves the *old*
text once more while refreshing in the background. **An edit therefore appears
on the second request after the cache expires, not the first.** Remember this
before deciding an edit "didn't work".

| Situation | Text used |
|---|---|
| Langfuse down, prompt already cached | Last fetched version |
| Langfuse down, nothing cached | Text in code |
| Prompt or label missing, bad keys | Text in code |

A cold fetch waits at most `LANGFUSE_PROMPT_TIMEOUT_SECONDS` (3) and doesn't
retry, since a user is waiting. The SDK logs a warning whenever it falls back.

The text in code is a safety net, not the source of truth. Once you edit a
prompt in Langfuse the two differ, and an outage at startup would bring the
code version back. `make seed-prompts` reports any difference, so copy
important changes back into the code.

### 2.4 Using it

```bash
cd infra && docker compose up -d && make seed-prompts
```

Seeding only creates what's missing and never overwrites an edit. Then, at
http://localhost:3000 under Prompts, create a new version and give it the
`production` label.

`LANGFUSE_PROMPT_LABEL` chooses the label an environment follows. Set it to
`staging` to try a version without affecting production. Run `make seed-prompts`
with that label too, or every prompt without it falls back to code.

Two cautions:
- The `answer` field instructions in `rag-orchestrator-system` match the
  `AgentAnswer` schema. Removing them brings back the failures from
  `docs/03-...md` §17.
- Changing a judge prompt changes what the scores mean. Don't compare RAG
  Triad results across judge prompt versions.

### 2.5 SDK version

The plan named SDK v3, but 5.x was current by the time this was built. Both
were tested against the pinned server (3.225.1), and 5.x is used. The client is
created with `tracing_enabled=False`: tracing arrives in 6c. The
`create_score()` problem from `docs/03-...md` §6 is a different API and doesn't
affect prompts. It hasn't been re-tested on 5.x.

### 2.6 Verification

124 tests pass (116 unit, 8 integration). Live, against one `rag-api` process
that was never restarted, with the cache set to 1 second and real `qwen3:8b`
answers. Version 2 added "end the answer with ZEBRA-42":

| Request | Marker in answer |
|---|---|
| Version 1 | no |
| First after publishing version 2 | no (cached text, refresh triggered) |
| Second after publishing | **yes** |
| First after moving `production` back to version 1 | yes (cached text) |
| Second after rollback | **no** |

The query rewriter and the three judges were checked by capturing the system
prompt their real wiring sends to the model: each one was the Langfuse text.
