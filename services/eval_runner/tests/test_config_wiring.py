"""The eval CLI must honor Settings rather than fall back to hidden defaults."""

from __future__ import annotations

import argparse
import json
from contextlib import asynccontextmanager

import httpx
from eval_runner import cli
from eval_runner.langfuse_logger import LangfuseScoreLogger
from providers import Settings


async def test_judge_model_uses_configured_ollama(monkeypatch, tmp_path) -> None:
    captured = {}
    real_build = cli.build_pydantic_ai_model

    def _capture(**kwargs):
        captured.update(kwargs)
        return real_build(use_mock=True)

    @asynccontextmanager
    async def _no_subprocess(**_kwargs):
        yield None

    monkeypatch.setattr(cli, "build_pydantic_ai_model", _capture)
    monkeypatch.setattr(cli, "connect_stdio", _no_subprocess)
    monkeypatch.setattr(cli, "load_golden_set", lambda _path: [])
    settings = Settings(
        _env_file=None,
        use_mock_llm=False,
        ollama_base_url="http://ollama.example:1",
        ollama_generation_model="custom",
        langfuse_public_key=None,
        langfuse_secret_key=None,
    )
    args = argparse.Namespace(
        golden_set=tmp_path, limit=None, with_generation=True, rag_api_url="http://x", top_k=10
    )

    await cli._run(args, settings)

    assert captured == {
        "use_mock": False,
        "base_url": "http://ollama.example:1",
        "model_name": "custom",
    }


def test_langfuse_logger_is_enabled_by_keys_from_env_file(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("LANGFUSE_PUBLIC_KEY=pk\nLANGFUSE_SECRET_KEY=sk\n")

    assert LangfuseScoreLogger(Settings(_env_file=env_file)).enabled
    assert not LangfuseScoreLogger(Settings(_env_file=None)).enabled


def test_scores_are_attached_to_the_answers_trace() -> None:
    posted = []

    def handler(request: httpx.Request) -> httpx.Response:
        posted.append(json.loads(request.content))
        return httpx.Response(200, json={})

    logger = LangfuseScoreLogger(Settings(_env_file=None))
    logger._client = httpx.Client(  # noqa: SLF001
        base_url="http://langfuse.test", transport=httpx.MockTransport(handler)
    )
    logger.log_case_scores("trace-1", {"mrr": 0.5}, case_id="case-1")

    assert posted[0]["traceId"] == "trace-1"
    assert posted[0]["metadata"] == {"case_id": "case-1"}
