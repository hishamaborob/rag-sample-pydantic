"""PromptProvider adapters: versioned prompts from Langfuse, or the text in code.

The Langfuse SDK caches each prompt for `langfuse_prompt_cache_ttl_seconds`.
Once that expires, the next call still gets the old text immediately and
triggers a background refresh, so an edit shows up on the call after that.
If Langfuse goes down, cached prompts keep being served.
"""

from __future__ import annotations

from contracts import Prompt, PromptProvider
from langfuse import Langfuse
from opentelemetry import trace

from .settings import Settings


class StaticPromptProvider:
    """Always uses the text in code: for tests, or when Langfuse isn't configured."""

    def get(self, prompt: Prompt) -> str:
        return prompt.text


class LangfusePromptProvider:
    def __init__(
        self, client: Langfuse, *, label: str, cache_ttl_seconds: int, timeout_seconds: int
    ) -> None:
        self._client = client
        self._label = label
        self._cache_ttl_seconds = cache_ttl_seconds
        self._timeout_seconds = timeout_seconds

    def get(self, prompt: Prompt) -> str:
        # max_retries=0: this is on the request path, and there's a fallback.
        resolved = self._client.get_prompt(
            prompt.name,
            label=self._label,
            type="text",
            fallback=prompt.text,
            cache_ttl_seconds=self._cache_ttl_seconds,
            fetch_timeout_seconds=self._timeout_seconds,
            max_retries=0,
        )
        # Runs inside the agent's span, so the trace shows which version was used.
        trace.get_current_span().set_attributes(
            {
                "prompt.name": prompt.name,
                "prompt.version": "code" if resolved.is_fallback else str(resolved.version),
            }
        )
        return resolved.prompt


def build_langfuse_client(settings: Settings) -> Langfuse | None:
    """None when no keys are configured."""
    if not (settings.langfuse_public_key and settings.langfuse_secret_key):
        return None
    return Langfuse(
        public_key=settings.langfuse_public_key,
        secret_key=settings.langfuse_secret_key,
        base_url=settings.langfuse_host,
        tracing_enabled=False,
    )


def build_prompt_provider(settings: Settings) -> PromptProvider:
    client = build_langfuse_client(settings)
    if client is None:
        return StaticPromptProvider()
    return LangfusePromptProvider(
        client,
        label=settings.langfuse_prompt_label,
        cache_ttl_seconds=settings.langfuse_prompt_cache_ttl_seconds,
        timeout_seconds=settings.langfuse_prompt_timeout_seconds,
    )
