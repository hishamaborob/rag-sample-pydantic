from __future__ import annotations

import json

import httpx
import pytest
from contracts import Prompt, PromptProvider
from langfuse import Langfuse
from providers import (
    LangfusePromptProvider,
    Settings,
    StaticPromptProvider,
    build_prompt_provider,
)

PROMPT = Prompt(name="some-prompt", text="text in code")


def _provider(handler, public_key: str, cache_ttl_seconds: int = 0) -> LangfusePromptProvider:
    # The SDK shares one client per public key, so each test needs its own.
    client = Langfuse(
        public_key=public_key,
        secret_key="sk",
        base_url="http://langfuse.test",
        httpx_client=httpx.Client(transport=httpx.MockTransport(handler)),
        tracing_enabled=False,
    )
    return LangfusePromptProvider(
        client, label="staging", cache_ttl_seconds=cache_ttl_seconds, timeout_seconds=1
    )


def _prompt_response(text: str) -> httpx.Response:
    body = {
        "name": PROMPT.name,
        "version": 2,
        "type": "text",
        "prompt": text,
        "config": {},
        "labels": ["staging"],
        "tags": [],
    }
    return httpx.Response(200, content=json.dumps(body))


def test_uses_the_labelled_langfuse_version() -> None:
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return _prompt_response("edited in langfuse")

    assert _provider(handler, "pk-ok").get(PROMPT) == "edited in langfuse"
    assert requests[0].url.path.endswith("/some-prompt")
    assert requests[0].url.params["label"] == "staging"


def test_edited_prompt_is_picked_up_by_the_same_provider() -> None:
    texts = iter(["first", "second"])
    provider = _provider(lambda _: _prompt_response(next(texts)), "pk-edit")

    assert [provider.get(PROMPT), provider.get(PROMPT)] == ["first", "second"]


@pytest.mark.parametrize("status", [401, 404, 500])
def test_falls_back_to_code_on_http_error(status: int) -> None:
    provider = _provider(lambda _: httpx.Response(status, json={}), f"pk-{status}")

    assert provider.get(PROMPT) == PROMPT.text


def test_falls_back_to_code_when_unreachable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    assert _provider(handler, "pk-down").get(PROMPT) == PROMPT.text


def test_without_keys_prompts_come_from_code() -> None:
    settings = Settings(_env_file=None, langfuse_public_key=None, langfuse_secret_key=None)
    provider = build_prompt_provider(settings)

    assert isinstance(provider, StaticPromptProvider)
    assert isinstance(provider, PromptProvider)
    assert provider.get(PROMPT) == PROMPT.text
