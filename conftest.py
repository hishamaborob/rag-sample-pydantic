"""Fixtures shared by every package's tests."""

from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from providers.tracing import build_tracer_provider
from pydantic_ai import Agent
from pydantic_ai.models.instrumented import InstrumentationSettings


@pytest.fixture(scope="session")
def _span_exporter() -> InMemorySpanExporter:
    # OpenTelemetry allows setting the global provider only once per process.
    exporter = InMemorySpanExporter()
    provider = build_tracer_provider("tests")
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    return exporter


@pytest.fixture
def record_spans(
    _span_exporter: InMemorySpanExporter,
) -> Iterator[Callable[..., Callable[[], list[ReadableSpan]]]]:
    """Call it to start recording; call what it returns to get finished spans."""

    def start(*, include_content: bool = True) -> Callable[[], list[ReadableSpan]]:
        Agent.instrument_all(InstrumentationSettings(include_content=include_content))
        _span_exporter.clear()
        return lambda: list(_span_exporter.get_finished_spans())

    yield start
    Agent.instrument_all(False)
