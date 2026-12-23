"""Eval CLI.

uv run eval                                    # retrieval-only (Recall@K, MRR)
uv run eval --limit 5                          # same, but only 5 cases spread across the corpus
uv run eval --with-generation                  # + RAG Triad against a running rag-api
USE_MOCK_LLM=true EMBEDDING_PROVIDER=offline uv run eval   # no-daemon path
"""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

import httpx
from providers import (
    Settings,
    build_prompt_provider,
    build_pydantic_ai_model,
    configure_tracing,
    connect_stdio,
)

from .golden_set import load_golden_set, select_cases
from .langfuse_logger import LangfuseScoreLogger
from .rag_triad import (
    ANSWER_RELEVANCE_PROMPT,
    CONTEXT_RELEVANCE_PROMPT,
    FAITHFULNESS_PROMPT,
    build_judge_agent,
)
from .runner import EvalReport, EvalRunner


def _print_report(report: EvalReport, top_k: int, with_generation: bool) -> None:
    print(f"Cases: {len(report.case_results)}")
    print(f"Recall@{top_k}: {_fmt(report.mean_recall_at_k)}")
    print(f"MRR:        {_fmt(report.mean_reciprocal_rank)}")
    if with_generation:
        print(f"Context Relevance: {_fmt(report.mean_context_relevance)}")
        print(f"Faithfulness:      {_fmt(report.mean_faithfulness)}")
        print(f"Answer Relevance:  {_fmt(report.mean_answer_relevance)}")
        skipped = sum(1 for r in report.case_results if r.generation_error)
        if skipped:
            print(f"({skipped} case(s) skipped RAG Triad — rag_api unreachable; see --help)")


def _fmt(value: float | None) -> str:
    return f"{value:.3f}" if value is not None else "n/a"


async def _run(args: argparse.Namespace, settings: Settings) -> None:
    all_cases = load_golden_set(args.golden_set)
    cases = select_cases(all_cases, args.limit)
    if args.limit is not None:
        print(f"Running {len(cases)}/{len(all_cases)} cases: {[c.case_id for c in cases]}")

    async with connect_stdio(
        env_overrides={"EMBEDDING_PROVIDER": settings.embedding_provider}
    ) as retrieval_client:
        http_client = None
        context_relevance_agent = faithfulness_agent = answer_relevance_agent = None
        if args.with_generation:
            model = build_pydantic_ai_model(
                use_mock=settings.use_mock_llm,
                base_url=settings.ollama_base_url,
                model_name=settings.ollama_generation_model,
            )
            prompts = build_prompt_provider(settings)
            http_client = httpx.AsyncClient(
                base_url=args.rag_api_url, timeout=settings.eval_http_timeout_seconds
            )
            context_relevance_agent = build_judge_agent(model, CONTEXT_RELEVANCE_PROMPT, prompts)
            faithfulness_agent = build_judge_agent(model, FAITHFULNESS_PROMPT, prompts)
            answer_relevance_agent = build_judge_agent(model, ANSWER_RELEVANCE_PROMPT, prompts)

        runner = EvalRunner(
            retrieval_client=retrieval_client,
            top_k=args.top_k,
            http_client=http_client,
            context_relevance_agent=context_relevance_agent,
            faithfulness_agent=faithfulness_agent,
            answer_relevance_agent=answer_relevance_agent,
            trace_content=settings.langfuse_trace_content,
        )
        report = await runner.run(cases)
        if http_client is not None:
            await http_client.aclose()

    logger = LangfuseScoreLogger(settings)
    for result in report.case_results:
        scores = {"recall_at_k": result.recall_at_k, "mrr": result.reciprocal_rank}
        if result.context_relevance:
            scores["context_relevance"] = result.context_relevance.score
        if result.faithfulness:
            scores["faithfulness"] = result.faithfulness.score
        if result.answer_relevance:
            scores["answer_relevance"] = result.answer_relevance.score
        if result.trace_id is not None:
            logger.log_case_scores(result.trace_id, scores, case_id=result.case_id)
    logger.flush()

    _print_report(report, args.top_k, args.with_generation)
    print(f"Langfuse logging: {'enabled' if logger.enabled else 'disabled (no credentials)'}")


def main() -> None:
    settings = Settings()
    parser = argparse.ArgumentParser(description="Run the golden-set evaluation harness.")
    parser.add_argument("--golden-set", type=Path, default=Path("data/golden_set.jsonl"))
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Only run this many cases, evenly spread across the golden set "
        "(not just the first N, which would all share a document/role) — "
        "for a fast local check instead of the full run.",
    )
    parser.add_argument(
        "--with-generation",
        action="store_true",
        help="Also score the RAG Triad against a running rag-api (POST /query).",
    )
    parser.add_argument("--rag-api-url", default=settings.rag_api_url)
    args = parser.parse_args()
    configure_tracing(settings, "eval-runner")
    asyncio.run(_run(args, settings))


if __name__ == "__main__":
    main()
