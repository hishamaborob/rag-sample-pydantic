from __future__ import annotations

import base64

import pytest
from opentelemetry import trace
from opentelemetry.trace import SpanKind
from providers import Settings, configure_tracing, tracing


@pytest.fixture
def captured(monkeypatch) -> dict:
    """Stops configure_tracing from changing process-wide state."""
    captured: dict = {}

    class FakeExporter:
        def __init__(self, **kwargs) -> None:
            captured["exporter"] = kwargs

        def shutdown(self) -> None: ...

    monkeypatch.setattr(tracing, "OTLPSpanExporter", FakeExporter)
    monkeypatch.setattr(tracing.trace, "set_tracer_provider", lambda p: captured.update(provider=p))
    monkeypatch.setattr(
        tracing.Agent, "instrument_all", lambda s: captured.update(instrumentation=s)
    )
    return captured


def test_without_keys_nothing_is_configured(captured) -> None:
    settings = Settings(_env_file=None, langfuse_public_key=None, langfuse_secret_key=None)

    assert configure_tracing(settings, "svc") is False
    assert captured == {}


@pytest.mark.parametrize("content", [True, False])
def test_with_keys_exports_to_langfuse(captured, content: bool) -> None:
    settings = Settings(
        _env_file=None,
        langfuse_host="http://langfuse.test/",
        langfuse_public_key="pk",
        langfuse_secret_key="sk",
        langfuse_trace_content=content,
    )

    assert configure_tracing(settings, "svc") is True
    captured["provider"].shutdown()

    exporter = captured["exporter"]
    assert exporter["endpoint"] == "http://langfuse.test/api/public/otel/v1/traces"
    assert exporter["headers"]["Authorization"] == f"Basic {base64.b64encode(b'pk:sk').decode()}"
    assert captured["provider"].resource.attributes["service.name"] == "svc"
    assert captured["instrumentation"].include_content is content


def test_transport_spans_do_not_start_traces(record_spans) -> None:
    spans = record_spans()
    tracer = trace.get_tracer("test")

    def span(name: str, method: str | None = None):
        attributes = {"mcp.method.name": method} if method else {}
        return tracer.start_as_current_span(name, kind=SpanKind.SERVER, attributes=attributes)

    with span("GET /metrics"), tracer.start_as_current_span("child of scrape"):
        pass
    with span("init", "initialize"):
        pass
    with span("call", "tools/call"), span("list", "tools/list"):
        pass

    assert [s.name for s in spans()] == ["list", "call"]
