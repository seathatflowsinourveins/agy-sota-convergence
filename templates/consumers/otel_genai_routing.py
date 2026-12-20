"""Drop-in V1.1 consumer for OTel gen_ai.* routing (ADR-0010 / ADR-0012).

Routes telemetry cleanly across non-overlapping existing planes:
- OTel ``gen_ai.*`` metrics -> existing Prometheus / Grafana infrastructure plane
- OTel ``gen_ai.*`` traces  -> MLflow 3.18.1 OTLP target (``127.0.0.1:5000`` on WSL)
- Evaluation sample logs    -> Inspect View (``inspect-ai==0.3.297``)

Use trusted static identifiers and allowlisted counters at the source. Never attach raw
events, payloads, exception details or dynamic span names. Independently verify SDK and
Collector output before enabling export. This template does not attest a running endpoint.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

PINNED_VERSIONS: dict[str, str] = {
    "opentelemetry-api": "1.46.1",
    "opentelemetry-sdk": "1.46.1",
    "opentelemetry-exporter-otlp": "1.46.1",
    "opentelemetry-semantic-conventions": "0.67b1",
    "semantic-conventions-genai": "v0.1.0",
    "mlflow": "3.18.1",
    "inspect-ai": "0.3.297",
}

ALLOWED_GENAI_SPAN_ATTRS: frozenset[str] = frozenset(
    {
        "gen_ai.operation.name",
        "gen_ai.provider.name",
        "gen_ai.request.model",
        "gen_ai.response.model",
        "gen_ai.usage.input_tokens",
        "gen_ai.usage.output_tokens",
        "gen_ai.usage.cache_read.input_tokens",
        "gen_ai.usage.cache_creation.input_tokens",
    }
)


@dataclass(frozen=True)
class OTelRoutingConfig:
    """Declarative OTel GenAI routing targets (loopback / outbound-only safe)."""

    service_name: str
    mlflow_otlp_traces_endpoint: str = "http://127.0.0.1:5000/v1/traces"
    mlflow_experiment_id: str = "0"
    prometheus_otlp_metrics_endpoint: str = "http://127.0.0.1:4318/v1/metrics"
    inspect_view_log_dir: str = "logs/inspect"
    mac_local_listener_enabled: bool = False

    def validate(self) -> None:
        if not self.service_name.strip():
            raise ValueError("service_name must be non-empty")
        if not self.mlflow_experiment_id.strip():
            raise ValueError("mlflow_experiment_id must be non-empty")
        if self.mac_local_listener_enabled:
            raise ValueError("Mac telemetry must stay outbound-only (MAC_BROKER_PORTS=0)")
        for label, url in (
            ("mlflow_otlp_traces_endpoint", self.mlflow_otlp_traces_endpoint),
            ("prometheus_otlp_metrics_endpoint", self.prometheus_otlp_metrics_endpoint),
        ):
            parsed = urlparse(url)
            if parsed.scheme not in {"http", "https"} or not parsed.hostname:
                raise ValueError(f"Invalid OTLP endpoint for {label}: {url!r}")
            if parsed.hostname in {"0.0.0.0", "::"}:
                raise ValueError(f"Wildcard host forbidden for {label}: {url!r}")


def redact_genai_attributes(
    raw_attrs: dict[str, Any],
    *,
    approved_ids: dict[str, frozenset[str]],
) -> dict[str, str | int]:
    """Build source attributes from deployment-approved IDs and nonnegative counts only."""
    sanitized: dict[str, str | int] = {}
    for key in ALLOWED_GENAI_SPAN_ATTRS:
        if key not in raw_attrs:
            continue
        value = raw_attrs[key]
        if key.startswith("gen_ai.usage."):
            if type(value) is not int or value < 0:
                raise ValueError("Invalid GenAI token count")
        elif (
            not isinstance(value, str)
            or not value.strip()
            or value not in approved_ids.get(key, ())
        ):
            raise ValueError("Unapproved GenAI identifier")
        sanitized[key] = value
    if "gen_ai.provider.name" not in sanitized:
        raise ValueError("Missing gen_ai.provider.name")
    return sanitized


def record_genai_usage(
    tracer: Any, raw_attrs: dict[str, Any], *, approved_ids: dict[str, frozenset[str]]
) -> None:
    """Record a completed operation. No user code, exception capture or events enter the span."""
    attributes = redact_genai_attributes(raw_attrs, approved_ids=approved_ids)
    tracer.start_span("gen_ai.usage", attributes=attributes).end()


def build_otel_routing_plan(config: OTelRoutingConfig) -> dict[str, Any]:
    """Describe routes only. Configure native SDK providers and exporters independently."""
    config.validate()
    return {
        "pins": dict(PINNED_VERSIONS),
        "service_name": config.service_name,
        "routes": {
            "gen_ai_metrics": {
                "sink": "prometheus_grafana",
                "endpoint": config.prometheus_otlp_metrics_endpoint,
            },
            "gen_ai_traces": {
                "sink": "mlflow_otlp",
                "endpoint": config.mlflow_otlp_traces_endpoint,
                "headers": {
                    "x-mlflow-experiment-id": config.mlflow_experiment_id,
                },
            },
            "eval_logs": {
                "sink": "inspect_view",
                "log_dir": config.inspect_view_log_dir,
            },
        },
        "mac_outbound_only": not config.mac_local_listener_enabled,
    }
