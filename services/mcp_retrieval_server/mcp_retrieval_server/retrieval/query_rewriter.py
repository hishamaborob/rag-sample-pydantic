"""PydanticAI query rewriting / decomposition agent.

Turns one user query into up to 3 focused sub-queries for hybrid search.
The model is swappable via `providers.build_pydantic_ai_model` — `TestModel`
for deterministic no-daemon tests (and the default, since this stage's test
suite must not require Ollama), or an Ollama-backed model for the real path.

TestModel produces schema-valid but semantically empty output (it doesn't
read the prompt), so callers must never trust the plan alone: always search
the original query too and treat the plan as additive recall, not a
replacement. See `hybrid_search.py` / `tools.py` for where that happens.
"""

from __future__ import annotations

from contracts import AccessContext, Prompt, PromptProvider
from providers import build_pydantic_ai_model as build_model
from pydantic import BaseModel, Field
from pydantic_ai import Agent
from pydantic_ai.models import Model

SYSTEM_PROMPT = Prompt(
    name="query-rewrite-system",
    text="You decompose a user's question about an internal company knowledge base "
    "(AcmeCorp policies and engineering runbooks) into 1-3 focused sub-queries "
    "for a hybrid dense+sparse search system. Keep each sub-query short and "
    "specific. If the question is already simple and specific, return it "
    "unchanged as the only sub-query.",
)

__all__ = [
    "SYSTEM_PROMPT",
    "QueryPlan",
    "build_model",
    "build_query_rewrite_agent",
    "decompose_query",
]


class QueryPlan(BaseModel):
    sub_queries: list[str] = Field(min_length=1, max_length=3)


def build_query_rewrite_agent(
    model: Model, prompts: PromptProvider
) -> Agent[AccessContext, QueryPlan]:
    agent: Agent[AccessContext, QueryPlan] = Agent(
        model,
        deps_type=AccessContext,
        output_type=QueryPlan,
    )

    @agent.system_prompt
    def system_prompt() -> str:
        return prompts.get(SYSTEM_PROMPT)

    return agent


async def decompose_query(
    agent: Agent[AccessContext, QueryPlan], query: str, access: AccessContext
) -> QueryPlan:
    result = await agent.run(query, deps=access)
    return result.output
