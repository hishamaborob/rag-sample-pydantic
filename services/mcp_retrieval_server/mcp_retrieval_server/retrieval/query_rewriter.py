"""PydanticAI query rewriting / decomposition agent.

Turns one user query into up to 3 focused sub-queries for hybrid search.
The model is swappable: `TestModel` for deterministic no-daemon tests (and
as the default, since this stage's test suite must not require Ollama), or
an Ollama-backed `OpenAIChatModel` for the real path — Ollama exposes an
OpenAI-compatible `/v1` endpoint, which is PydanticAI's supported way to
point at it.

TestModel produces schema-valid but semantically empty output (it doesn't
read the prompt), so callers must never trust the plan alone: always search
the original query too and treat the plan as additive recall, not a
replacement. See `hybrid_search.py` / `tools.py` for where that happens.
"""

from __future__ import annotations

import os

from contracts import AccessContext
from pydantic import BaseModel, Field
from pydantic_ai import Agent
from pydantic_ai.models import Model
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.models.test import TestModel
from pydantic_ai.providers.openai import OpenAIProvider

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434"
DEFAULT_OLLAMA_MODEL = "qwen3:8b"

_SYSTEM_PROMPT = (
    "You decompose a user's question about an internal company knowledge base "
    "(AcmeCorp policies and engineering runbooks) into 1-3 focused sub-queries "
    "for a hybrid dense+sparse search system. Keep each sub-query short and "
    "specific. If the question is already simple and specific, return it "
    "unchanged as the only sub-query."
)


class QueryPlan(BaseModel):
    sub_queries: list[str] = Field(min_length=1, max_length=3)


def build_model(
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


def build_query_rewrite_agent(model: Model) -> Agent[AccessContext, QueryPlan]:
    return Agent(
        model,
        deps_type=AccessContext,
        output_type=QueryPlan,
        system_prompt=_SYSTEM_PROMPT,
    )


async def decompose_query(
    agent: Agent[AccessContext, QueryPlan], query: str, access: AccessContext
) -> QueryPlan:
    result = await agent.run(query, deps=access)
    return result.output
