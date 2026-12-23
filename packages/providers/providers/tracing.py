"""Sends OpenTelemetry traces to Langfuse. Does nothing without Langfuse keys.

Application code creates spans with the plain `opentelemetry` API and never
imports this module's exporter, so another OTLP backend only needs a change
here. Trace context crosses the stdio boundary by itself: the MCP SDK puts it
in every request's `_meta` and picks it up on the server side.
"""

from __future__ import annotations

import base64
from collections.abc import Sequence

from opentelemetry import trace
from opentelemetry.context import Context
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import (
    ALWAYS_ON,
    Decision,
    ParentBased,
    Sampler,
    SamplingResult,
)
from opentelemetry.trace import Link, SpanKind, TraceState
from opentelemetry.util.types import Attributes
from pydantic_ai import Agent
from pydantic_ai.models.instrumented import InstrumentationSettings

from .settings import Settings


class _SkipTransportTraces(Sampler):
    """Decides which spans may start a trace: our own, and MCP tool calls.

    FastAPI and the MCP SDK also create spans by themselves. Without this, every
    Prometheus scrape of /metrics and every MCP handshake would be a trace.
    """

    def should_sample(
        self,
        parent_context: Context | None,
        trace_id: int,
        name: str,
        kind: SpanKind | None = None,
        attributes: Attributes = None,
        links: Sequence[Link] | None = None,
        trace_state: TraceState | None = None,
    ) -> SamplingResult:
        is_transport = kind in (SpanKind.SERVER, SpanKind.CLIENT)
        if is_transport and (attributes or {}).get("mcp.method.name") != "tools/call":
            return SamplingResult(Decision.DROP)
        return ALWAYS_ON.should_sample(
            parent_context, trace_id, name, kind, attributes, links, trace_state
        )

    def get_description(self) -> str:
        return "SkipTransportTraces"


def build_tracer_provider(service_name: str) -> TracerProvider:
    return TracerProvider(
        resource=Resource.create({SERVICE_NAME: service_name}),
        sampler=ParentBased(root=_SkipTransportTraces()),
    )


def configure_tracing(settings: Settings, service_name: str) -> bool:
    """Call once per process, at startup. Returns whether tracing is on."""
    if not (settings.langfuse_public_key and settings.langfuse_secret_key):
        return False

    credentials = f"{settings.langfuse_public_key}:{settings.langfuse_secret_key}"
    exporter = OTLPSpanExporter(
        endpoint=f"{settings.langfuse_host.rstrip('/')}/api/public/otel/v1/traces",
        headers={
            "Authorization": f"Basic {base64.b64encode(credentials.encode()).decode()}",
            "x-langfuse-ingestion-version": "4",
        },
        timeout=settings.langfuse_timeout_seconds,
    )
    provider = build_tracer_provider(service_name)
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    # Adds a span with token usage for every agent run, model call and tool call.
    Agent.instrument_all(InstrumentationSettings(include_content=settings.langfuse_trace_content))
    return True


def flush_tracing() -> None:
    """Send buffered spans now. Blocking."""
    provider = trace.get_tracer_provider()
    if isinstance(provider, TracerProvider):
        provider.force_flush()
