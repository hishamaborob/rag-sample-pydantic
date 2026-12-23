"""Centralizes every env var this project's services read.

Before this module existed, `OLLAMA_BASE_URL`/`OLLAMA_GENERATION_MODEL`/the
DynamoDB connection block/`USE_MOCK_LLM` were each re-read with
`os.environ.get(key, default)` independently in `rag_api/main.py`,
`mcp_retrieval_server/server.py`, `ingestion_governance/cli.py`, and
`eval_runner/cli.py` — drifting defaults were only a matter of time (e.g.
`ingestion_governance/cli.py` hardcoded its Qdrant collection name instead of
reading `QDRANT_COLLECTION` like every other caller, fixed by this change).
One `Settings()` per process, built once at startup, replaces all of that.

Loads `.env` (repo root, since every `uv run ...`/`pytest` invocation in this
project runs from there) if one exists, via `env_file=".env"` below — copy
`.env.example` to `.env`, edit it, and every service picks it up with no
exports and no code change. A real process env var still wins over `.env`
(pydantic-settings' own precedence: init args > env vars > `.env` file >
field defaults below), so a deployed environment can just set real env vars
with no `.env` file at all, and `monkeypatch.setenv`/explicit subprocess
`env=` overrides in tests still win too — same `Settings()` call works
unmodified in every environment. The field defaults below are the last
resort: a fresh clone with no `.env` at all still runs, against local
Ollama/DynamoDB-Local/Qdrant, which is deliberate for a learning project
that should work out of the box.

`extra="ignore"` because `.env.example` documents a few vars no field here
reads (`QDRANT_API_KEY` — unused, since local Qdrant runs unauthenticated;
`PROMETHEUS_URL`/`GRAFANA_URL` — for humans to visit, not for any service to
read) — without it, copying `.env.example` verbatim would fail `Settings()`
construction entirely over vars that were never this class's problem.
"""

from __future__ import annotations

from typing import Any

import boto3
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- LLM runtime (Ollama) ---
    ollama_base_url: str = "http://localhost:11434"
    ollama_generation_model: str = "qwen3:8b"
    ollama_embedding_model: str = "embeddinggemma"
    # Empty => query-rewrite shares the generation model (see
    # effective_rewrite_model). Opt-in routing, not a default-on behavior —
    # see docs/03-phase3-eval-guardrails-observability.md for why.
    ollama_rewrite_model: str = ""
    use_mock_llm: bool = False

    # --- Embeddings / reranker ---
    embedding_provider: str = "ollama"
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"

    # --- DynamoDB (Local) ---
    dynamodb_endpoint_url: str = "http://localhost:8000"
    aws_region: str = "us-east-1"
    aws_access_key_id: str = "local"
    aws_secret_access_key: str = "local"

    # --- Qdrant ---
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "chunks"

    # --- services/rag_api ---
    rag_api_host: str = "0.0.0.0"
    rag_api_port: int = 8001
    log_level: str = "info"
    cors_allowed_origins: str = "http://localhost:5173"
    retrieval_cache_ttl_seconds: float = 300.0
    retrieval_cache_max_size: int = 256

    # --- services/eval_runner ---
    rag_api_url: str = "http://localhost:8001"

    # --- Observability: Langfuse ---
    langfuse_host: str = "https://cloud.langfuse.com"
    langfuse_public_key: str | None = None
    langfuse_secret_key: str | None = None

    @property
    def effective_rewrite_model(self) -> str:
        """`OLLAMA_REWRITE_MODEL` if set, else the generation model — see
        `mcp_retrieval_server/server.py`'s former `_rewrite_model_name()`.
        """
        return self.ollama_rewrite_model or self.ollama_generation_model

    @property
    def cors_allowed_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_allowed_origins.split(",") if origin.strip()]


def build_dynamo_resource(settings: Settings) -> Any:
    """The boto3 DynamoDB resource construction, previously duplicated
    verbatim in rag_api/main.py, mcp_retrieval_server/server.py, and
    ingestion_governance/cli.py.
    """
    return boto3.resource(
        "dynamodb",
        endpoint_url=settings.dynamodb_endpoint_url,
        region_name=settings.aws_region,
        aws_access_key_id=settings.aws_access_key_id,
        aws_secret_access_key=settings.aws_secret_access_key,
    )
