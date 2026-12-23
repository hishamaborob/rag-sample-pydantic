from contracts import AccessContext
from mcp_retrieval_server.retrieval.query_rewriter import (
    QueryPlan,
    build_model,
    build_query_rewrite_agent,
    decompose_query,
)
from providers import StaticPromptProvider


async def test_decompose_query_returns_schema_valid_plan_with_test_model() -> None:
    model = build_model(use_mock=True)
    agent = build_query_rewrite_agent(model, StaticPromptProvider())
    access = AccessContext(user_id="u1", role="engineering")

    plan = await decompose_query(agent, "How do I fix a VPN handshake error?", access)

    assert isinstance(plan, QueryPlan)
    assert 1 <= len(plan.sub_queries) <= 3
    assert all(isinstance(q, str) and q for q in plan.sub_queries)
