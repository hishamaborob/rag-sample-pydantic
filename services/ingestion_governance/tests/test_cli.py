from __future__ import annotations

import sys

import pytest
from ingestion_governance import cli


@pytest.mark.parametrize(
    ("argv", "expected"), [([], "offline"), (["--embedding-provider", "ollama"], "ollama")]
)
def test_embedding_provider_comes_from_settings_unless_flag_overrides(
    monkeypatch, argv, expected
) -> None:
    seen = []

    class _NoopPipeline:
        async def ingest_path(self, _source):
            return []

    def _build(_strategy, settings):
        seen.append(settings.embedding_provider)
        return _NoopPipeline()

    monkeypatch.setenv("EMBEDDING_PROVIDER", "offline")
    monkeypatch.setattr(cli, "build_pipeline", _build)
    monkeypatch.setattr(sys, "argv", ["ingest", *argv])

    cli.main()

    assert seen == [expected]
