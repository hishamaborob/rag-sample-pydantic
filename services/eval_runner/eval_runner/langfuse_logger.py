"""Optional Langfuse score logging — no-ops without credentials.

Consistent with this project's "external providers are optional, never
required for tests" rule (see .env.example): LANGFUSE_PUBLIC_KEY/
LANGFUSE_SECRET_KEY are unset by default, so `enabled` is False and every
call here is a silent no-op. Set both (exported or in .env) to actually log
scores — infra/docker-compose.yml's self-hosted stack auto-provisions a
working key pair, already wired into .env.example.

Posts directly to the `POST /api/public/scores` REST endpoint rather than
using the `langfuse` Python SDK's own `create_score()`: that method sends a
malformed request body against this project's self-hosted Langfuse version
(verified directly — the SDK's batched payload is rejected with "expected
object, received array"), while the same score posted to this endpoint
succeeds and is confirmed to land in Langfuse's ClickHouse store. A failed
score POST is logged and skipped, not raised — a flaky observability
backend shouldn't fail the whole eval run.
"""

from __future__ import annotations

import httpx
from providers import Settings


class LangfuseScoreLogger:
    def __init__(self, settings: Settings) -> None:
        self._client: httpx.Client | None = None
        if settings.langfuse_public_key and settings.langfuse_secret_key:
            self._client = httpx.Client(
                base_url=settings.langfuse_host,
                auth=(settings.langfuse_public_key, settings.langfuse_secret_key),
                timeout=settings.langfuse_timeout_seconds,
            )

    @property
    def enabled(self) -> bool:
        return self._client is not None

    def log_case_scores(self, trace_id: str, scores: dict[str, float], *, case_id: str) -> None:
        if self._client is None:
            return
        for name, value in scores.items():
            try:
                response = self._client.post(
                    "/api/public/scores",
                    json={
                        "name": name,
                        "value": value,
                        "traceId": trace_id,
                        "metadata": {"case_id": case_id},
                        "dataType": "NUMERIC",
                    },
                )
                response.raise_for_status()
            except httpx.HTTPError as exc:
                print(f"Langfuse: failed to log score {name!r} for {case_id}: {exc}")

    def flush(self) -> None:
        if self._client is not None:
            self._client.close()
