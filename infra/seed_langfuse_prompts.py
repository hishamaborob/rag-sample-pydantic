"""Create every prompt in Langfuse, from the text in code.

    make seed-prompts   (or: uv run --group infra python infra/seed_langfuse_prompts.py)

Safe to re-run: a prompt that already has a version with the configured label
is left alone, so this never overwrites an edit made in the Langfuse UI.
"""

from __future__ import annotations

import sys

from eval_runner.rag_triad import (
    ANSWER_RELEVANCE_PROMPT,
    CONTEXT_RELEVANCE_PROMPT,
    FAITHFULNESS_PROMPT,
)
from langfuse.api import NotFoundError
from mcp_retrieval_server.retrieval.query_rewriter import SYSTEM_PROMPT as QUERY_REWRITE_PROMPT
from providers import Settings, build_langfuse_client
from rag_api.agent import SYSTEM_PROMPT as ORCHESTRATOR_PROMPT

ALL_PROMPTS = [
    ORCHESTRATOR_PROMPT,
    QUERY_REWRITE_PROMPT,
    CONTEXT_RELEVANCE_PROMPT,
    FAITHFULNESS_PROMPT,
    ANSWER_RELEVANCE_PROMPT,
]


def seed() -> None:
    settings = Settings()
    client = build_langfuse_client(settings)
    if client is None:
        sys.exit("LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY must be set (see .env.example).")

    label = settings.langfuse_prompt_label
    for prompt in ALL_PROMPTS:
        try:
            existing = client.get_prompt(prompt.name, label=label, cache_ttl_seconds=0)
        except NotFoundError:
            created = client.create_prompt(name=prompt.name, prompt=prompt.text, labels=[label])
            print(f"[created] {prompt.name} v{created.version} ({label})")
        else:
            note = "" if existing.prompt == prompt.text else ", differs from the text in code"
            print(f"[skip] {prompt.name} v{existing.version} already exists{note}")


if __name__ == "__main__":
    seed()
