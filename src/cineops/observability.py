from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from uuid import uuid4

from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

SENSITIVE_PATTERN = re.compile(
    r"(?i)(authorization|password|api[_-]?key|screenplay|bearer)\s*[:=]\s*([^\s,;]+)"
)
ALLOWED_ATTRIBUTES = {
    "service",
    "operation",
    "status",
    "provider",
    "risk_level",
    "department",
}


class SensitiveDataFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = SENSITIVE_PATTERN.sub(r"\1=[REDACTED]", record.getMessage())
        record.args = ()
        return True


def safe_attributes(attributes: dict[str, str | int | float]) -> dict[str, str | int | float]:
    return {key: value for key, value in attributes.items() if key in ALLOWED_ATTRIBUTES}


def configure_observability(service_name: str, endpoint: str = "") -> None:
    resource = Resource.create({"service.name": service_name})
    tracer_provider = TracerProvider(resource=resource)
    if endpoint:
        tracer_provider.add_span_processor(
            BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint.rstrip('/')}/v1/traces"))
        )
    trace.set_tracer_provider(tracer_provider)
    readers = []
    if endpoint:
        readers.append(
            PeriodicExportingMetricReader(
                OTLPMetricExporter(endpoint=f"{endpoint.rstrip('/')}/v1/metrics")
            )
        )
    metrics.set_meter_provider(MeterProvider(resource=resource, metric_readers=readers))
    logging.getLogger().addFilter(SensitiveDataFilter())


@dataclass
class Telemetry:
    service_name: str = "cineops-api"

    def __post_init__(self) -> None:
        meter = metrics.get_meter(self.service_name)
        self.request_duration = meter.create_histogram("cineops.http.request.duration", unit="ms")
        self.ai_duration = meter.create_histogram("cineops.ai.request.duration", unit="ms")
        self.ai_failures = meter.create_counter("cineops.ai.request.failures")
        self.production_risks = meter.create_up_down_counter("cineops.production.risks")
        self.budget_variance = meter.create_gauge("cineops.production.budget.variance", unit="USD")
        self.schedule_delay = meter.create_gauge("cineops.production.schedule.delay", unit="h")

    def record_request(self, duration_ms: float, operation: str, status: str) -> None:
        self.request_duration.record(
            duration_ms,
            safe_attributes(
                {"service": self.service_name, "operation": operation, "status": status}
            ),
        )

    def record_risk(self, risk_level: str, department: str) -> None:
        self.production_risks.add(
            1, safe_attributes({"risk_level": risk_level, "department": department})
        )


def correlation_id(incoming: str | None = None) -> str:
    if incoming and re.fullmatch(r"[A-Za-z0-9._-]{8,64}", incoming):
        return incoming
    return uuid4().hex
