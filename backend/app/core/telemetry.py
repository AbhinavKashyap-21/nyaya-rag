from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    ConsoleSpanExporter,
    SimpleSpanProcessor,
)
from opentelemetry.trace import Span, Tracer


def configure_telemetry(
    service_name: str = "nyaya-rag",
    otlp_endpoint: str | None = None,
    enable_console_exporter: bool = False,
) -> Tracer:
    """Initializes the OpenTelemetry TracerProvider and returns a named tracer."""
    current_provider = trace.get_tracer_provider()
    if not isinstance(current_provider, TracerProvider):
        resource = Resource.create({"service.name": service_name})
        provider = TracerProvider(resource=resource)

        if otlp_endpoint:
            # Optional OTLP gRPC exporter when an OTLP endpoint is configured
            from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter

            otlp_exporter = OTLPSpanExporter(endpoint=otlp_endpoint)
            provider.add_span_processor(BatchSpanProcessor(otlp_exporter))

        if enable_console_exporter:
            provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))

        trace.set_tracer_provider(provider)

    return trace.get_tracer(service_name)


def set_span_attributes(span: Span, attributes: dict[str, Any]) -> None:
    """Sets primitive attributes on an active OpenTelemetry span."""
    for key, value in attributes.items():
        if isinstance(value, (str, int, float, bool)):
            span.set_attribute(key, value)
        elif isinstance(value, (list, tuple)):
            span.set_attribute(key, [str(item) for item in value])
        elif value is not None:
            span.set_attribute(key, str(value))


@contextmanager
def legal_span(
    tracer: Tracer,
    span_name: str,
    attributes: dict[str, Any] | None = None,
) -> Iterator[Span]:
    """Context manager creating a span with sanitized primitive attributes."""
    with tracer.start_as_current_span(span_name) as span:
        if attributes:
            set_span_attributes(span, attributes)
        yield span