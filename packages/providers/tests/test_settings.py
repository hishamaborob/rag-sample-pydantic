"""Settings centralizes every env var previously duplicated across
rag_api/mcp_retrieval_server/ingestion_governance/eval_runner — see
providers.settings's module docstring. Model routing (effective_rewrite_model)
used to be server._rewrite_model_name in mcp_retrieval_server; moved here with
its tests once the logic moved.
"""

from __future__ import annotations

from providers import Settings


def test_effective_rewrite_model_defaults_to_generation_model(monkeypatch) -> None:
    monkeypatch.setenv("OLLAMA_GENERATION_MODEL", "qwen3:8b")
    monkeypatch.delenv("OLLAMA_REWRITE_MODEL", raising=False)

    assert Settings().effective_rewrite_model == "qwen3:8b"


def test_effective_rewrite_model_honors_explicit_override(monkeypatch) -> None:
    monkeypatch.setenv("OLLAMA_GENERATION_MODEL", "qwen3:8b")
    monkeypatch.setenv("OLLAMA_REWRITE_MODEL", "qwen3:4b")

    assert Settings().effective_rewrite_model == "qwen3:4b"


def test_cors_allowed_origins_list_splits_and_strips(monkeypatch) -> None:
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "http://localhost:5173, http://localhost:4173")

    assert Settings().cors_allowed_origins_list == [
        "http://localhost:5173",
        "http://localhost:4173",
    ]


def test_cors_allowed_origins_list_default(monkeypatch) -> None:
    monkeypatch.delenv("CORS_ALLOWED_ORIGINS", raising=False)

    assert Settings().cors_allowed_origins_list == ["http://localhost:5173"]
