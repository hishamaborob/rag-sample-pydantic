from eval_runner.rag_triad import (
    CONTEXT_RELEVANCE_PROMPT,
    Score,
    build_judge_agent,
    score_answer_relevance,
    score_context_relevance,
    score_faithfulness,
)
from providers import StaticPromptProvider, build_pydantic_ai_model


async def test_context_relevance_judge_returns_schema_valid_score() -> None:
    agent = build_judge_agent(
        build_pydantic_ai_model(use_mock=True), CONTEXT_RELEVANCE_PROMPT, StaticPromptProvider()
    )
    score = await score_context_relevance(agent, "question", "context")
    assert isinstance(score, Score)
    assert 0.0 <= score.score <= 1.0


async def test_faithfulness_judge_returns_schema_valid_score() -> None:
    agent = build_judge_agent(
        build_pydantic_ai_model(use_mock=True), CONTEXT_RELEVANCE_PROMPT, StaticPromptProvider()
    )
    score = await score_faithfulness(agent, "context", "answer")
    assert isinstance(score, Score)
    assert 0.0 <= score.score <= 1.0


async def test_answer_relevance_judge_returns_schema_valid_score() -> None:
    agent = build_judge_agent(
        build_pydantic_ai_model(use_mock=True), CONTEXT_RELEVANCE_PROMPT, StaticPromptProvider()
    )
    score = await score_answer_relevance(agent, "question", "answer")
    assert isinstance(score, Score)
    assert 0.0 <= score.score <= 1.0
