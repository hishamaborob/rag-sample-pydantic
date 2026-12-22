"""Model routing: query decomposition can use a different (e.g. smaller)
model than generation via OLLAMA_REWRITE_MODEL, defaulting to whatever
OLLAMA_GENERATION_MODEL is set to when unset — see server._rewrite_model_name's
docstring for why the default is "same model" rather than a hardcoded
smaller one.
"""

from __future__ import annotations

from mcp_retrieval_server.server import _rewrite_model_name


def test_rewrite_model_defaults_to_generation_model(monkeypatch) -> None:
    monkeypatch.setenv("OLLAMA_GENERATION_MODEL", "qwen3:8b")
    monkeypatch.delenv("OLLAMA_REWRITE_MODEL", raising=False)

    assert _rewrite_model_name() == "qwen3:8b"


def test_rewrite_model_honors_explicit_override(monkeypatch) -> None:
    monkeypatch.setenv("OLLAMA_GENERATION_MODEL", "qwen3:8b")
    monkeypatch.setenv("OLLAMA_REWRITE_MODEL", "qwen3:4b")

    assert _rewrite_model_name() == "qwen3:4b"
