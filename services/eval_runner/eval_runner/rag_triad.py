"""RAG Triad: Context Relevance, Faithfulness, Answer Relevance.

Each is a small PydanticAI judge agent (`output_type=Score`) with a
swappable model via `providers.build_pydantic_ai_model` — `TestModel` for
deterministic no-daemon tests, Ollama for real judgments.

Same caveat as every other agent in this project: `TestModel` produces
schema-valid but content-blind scores (it doesn't read the prompt), so the
no-daemon test suite can only prove the judges are wired correctly — not
that they judge accurately. Real scoring requires a real model.
"""

from __future__ import annotations

from contracts import Prompt, PromptProvider
from pydantic import BaseModel, Field
from pydantic_ai import Agent
from pydantic_ai.models import Model

CONTEXT_RELEVANCE_PROMPT = Prompt(
    name="rag-triad-context-relevance",
    text="You judge retrieval quality for a RAG system. Given a QUESTION and the "
    "CONTEXT that was retrieved for it, score from 0.0 (completely irrelevant) "
    "to 1.0 (directly relevant and sufficient to answer the question) how "
    "relevant the context is to the question. Be strict: context that is "
    "topically related but doesn't actually address the question scores low.",
)

FAITHFULNESS_PROMPT = Prompt(
    name="rag-triad-faithfulness",
    text="You judge groundedness for a RAG system. Given the CONTEXT that was "
    "retrieved and the ANSWER that was generated, score from 0.0 (the answer "
    "contains claims not supported by the context — hallucination) to 1.0 "
    "(every claim in the answer is directly supported by the context).",
)

ANSWER_RELEVANCE_PROMPT = Prompt(
    name="rag-triad-answer-relevance",
    text="You judge answer quality for a RAG system. Given a QUESTION and the "
    "ANSWER that was generated, score from 0.0 (doesn't address the question "
    "at all) to 1.0 (directly and completely addresses the question).",
)


class Score(BaseModel):
    score: float = Field(ge=0.0, le=1.0)
    reasoning: str


def build_judge_agent(model: Model, prompt: Prompt, prompts: PromptProvider) -> Agent[None, Score]:
    agent: Agent[None, Score] = Agent(model, output_type=Score)

    @agent.system_prompt
    def system_prompt() -> str:
        return prompts.get(prompt)

    return agent


async def score_context_relevance(agent: Agent[None, Score], question: str, context: str) -> Score:
    result = await agent.run(f"QUESTION:\n{question}\n\nCONTEXT:\n{context}")
    return result.output


async def score_faithfulness(agent: Agent[None, Score], context: str, answer: str) -> Score:
    result = await agent.run(f"CONTEXT:\n{context}\n\nANSWER:\n{answer}")
    return result.output


async def score_answer_relevance(agent: Agent[None, Score], question: str, answer: str) -> Score:
    result = await agent.run(f"QUESTION:\n{question}\n\nANSWER:\n{answer}")
    return result.output
