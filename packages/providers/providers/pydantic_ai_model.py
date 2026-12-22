"""Builds the swappable PydanticAI `Model` used by every agent in this
project — `TestModel` for deterministic no-daemon tests, or an
Ollama-backed `OpenAIChatModel` for real (Ollama's `/v1` endpoint is
OpenAI-compatible, which is PydanticAI's supported way to point at it).

Shared because the same swap logic was independently duplicated in
`mcp_retrieval_server`'s query-rewrite agent and `rag_api`'s orchestrator
agent before `eval_runner`'s judge agents made it three copies.
"""

from __future__ import annotations

import os

from pydantic_ai.models import Model
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.models.test import TestModel
from pydantic_ai.providers.openai import OpenAIProvider

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434"
DEFAULT_OLLAMA_MODEL = "qwen3:8b"


def build_pydantic_ai_model(
    *,
    use_mock: bool = True,
    base_url: str = DEFAULT_OLLAMA_BASE_URL,
    model_name: str = DEFAULT_OLLAMA_MODEL,
) -> Model:
    if use_mock:
        return TestModel()
    return OpenAIChatModel(
        model_name, provider=OpenAIProvider(base_url=f"{base_url}/v1", api_key="ollama")
    )
