"""Settings is the single source of config defaults. Every test passes
`_env_file=None` (or its own file) so a developer's real .env can't change
the result.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from providers import Settings, build_pydantic_ai_model
from pydantic import ValidationError

ENV_EXAMPLE = Path(__file__).parents[3] / ".env.example"
FOR_HUMANS_ONLY = {"prometheus_url", "grafana_url"}
# Real values in .env.example, deliberately unset in code: no keys => no logging.
LANGFUSE_KEYS = {"langfuse_public_key", "langfuse_secret_key"}


@pytest.fixture(autouse=True)
def _no_exported_settings(monkeypatch) -> None:
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)


def test_env_example_documents_every_setting_and_nothing_else() -> None:
    documented = {
        line.split("=", 1)[0].lower()
        for line in ENV_EXAMPLE.read_text().splitlines()
        if "=" in line and not line.startswith("#")
    }

    assert documented - FOR_HUMANS_ONLY == set(Settings.model_fields)


def test_env_example_values_match_code_defaults() -> None:
    from_example = Settings(_env_file=ENV_EXAMPLE).model_dump(exclude=LANGFUSE_KEYS)
    from_code = Settings(_env_file=None).model_dump(exclude=LANGFUSE_KEYS)
    from_example["qdrant_api_key"] = from_example["qdrant_api_key"] or None

    assert from_example == from_code


def test_exported_var_beats_env_file_which_beats_default(tmp_path, monkeypatch) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("QDRANT_COLLECTION=from_file\nAWS_REGION=from_file\n")
    monkeypatch.setenv("QDRANT_COLLECTION", "exported")

    settings = Settings(_env_file=env_file)

    assert settings.qdrant_collection == "exported"
    assert settings.aws_region == "from_file"
    assert settings.rag_api_port == 8001


def test_effective_rewrite_model_defaults_to_generation_model() -> None:
    settings = Settings(_env_file=None, ollama_generation_model="gen")

    assert settings.effective_rewrite_model == "gen"


def test_effective_rewrite_model_honors_explicit_override() -> None:
    settings = Settings(
        _env_file=None, ollama_generation_model="gen", ollama_rewrite_model="rewrite"
    )

    assert settings.effective_rewrite_model == "rewrite"


def test_cors_allowed_origins_list_splits_and_strips() -> None:
    settings = Settings(_env_file=None, cors_allowed_origins="http://a:1, http://b:2,")

    assert settings.cors_allowed_origins_list == ["http://a:1", "http://b:2"]


def test_unknown_embedding_provider_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, embedding_provider="olama")


def test_real_model_without_explicit_config_is_rejected() -> None:
    with pytest.raises(ValueError, match="required"):
        build_pydantic_ai_model(use_mock=False)
