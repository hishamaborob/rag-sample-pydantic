"""Prometheus metric definitions, scraped by `infra/prometheus` at `/metrics`.

Defined once at module import time (not per-request, not per-app) so that
creating multiple `FastAPI` apps in tests (`create_app()` is called once per
test) never re-registers a collector against the global `prometheus_client`
registry — only `main.py`'s single real process and this module's import
matter for registration; `/metrics` itself just reads the current values.

Histogram buckets are chosen around the project's <3s end-to-end latency
target (see docs/00-architecture.md) — fine enough below 3s to see where
time actually goes, coarse above it since "slow" is enough detail there.
"""

from __future__ import annotations

from prometheus_client import Counter, Histogram

_LATENCY_BUCKETS = (0.05, 0.1, 0.25, 0.5, 1.0, 1.5, 2.0, 3.0, 5.0, 10.0, 30.0, 60.0)

E2E_LATENCY_SECONDS = Histogram(
    "rag_e2e_latency_seconds",
    "End-to-end /query latency, guardrails through citation building.",
    buckets=_LATENCY_BUCKETS,
)

STAGE_LATENCY_SECONDS = Histogram(
    "rag_stage_latency_seconds",
    "Per-stage latency within /query.",
    labelnames=("stage",),
    buckets=_LATENCY_BUCKETS,
)

CACHE_REQUESTS_TOTAL = Counter(
    "rag_cache_requests_total",
    "Retrieval cache lookups, labeled by outcome.",
    labelnames=("result",),  # "hit" | "miss"
)

GUARDRAIL_BLOCKS_TOTAL = Counter(
    "rag_guardrail_blocks_total",
    "Requests a guardrail flagged or stripped content from.",
    labelnames=("guardrail",),  # "input" | "output"
)

FEEDBACK_TOTAL = Counter(
    "rag_feedback_total",
    "Yes/No feedback events submitted via /feedback.",
    labelnames=("helpful",),  # "true" | "false"
)

GENERATION_FAILURES_TOTAL = Counter(
    "rag_generation_failures_total",
    "Requests where the model's final response never validated against "
    "AgentAnswer even after retries, degraded to a canned fallback answer.",
)
