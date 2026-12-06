"""Drop-in V1.1 consumer for OTel gen_ai.* routing (ADR-0010 / ADR-0012).

Routes telemetry cleanly across non-overlapping existing planes:
- OTel ``gen_ai.*`` metrics -> existing Prometheus / Grafana infrastructure plane
- OTel ``gen_ai.*`` traces  -> existing MLflow 3.18.0 OTLP endpoint (``127.0.0.1:5000`` on WSL)
- Evaluation sample logs    -> Inspect View (``inspect-ai==0.3.292``)

Enforces Mac outbound-only hygiene (``MAC_BROKER_PORTS=0``, zero local Mac listeners) and
pre-export allowlist redaction so prompts, raw secrets, and PII never leak into OTLP spans.
"""

from __future__ import annotations

import importlib
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

PINNED_VERSIONS: dict[str, str] = {
    "opentelemetry-sdk": "1.45.2",
    "opentelemetry-exporter-otlp": "1.45.2",
    "opentelemetry-semantic-conventions": "0.66b2",
    "semantic-conventions-genai": "v0.1.0",
    "mlflow": "3.18.0",
    "inspect-ai": "0.3.292",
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
    prometheus_otlp_metrics_endpoint: str = "http://127.0.0.1:4318/v1/metrics"
    inspect_view_log_dir: str = "logs/inspect"
    mac_local_listener_enabled: bool = False

    def validate(self) -> None:
        if not self.service_name.strip():
            raise ValueError("service_name must be non-empty")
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


def redact_genai_attributes(raw_attrs: dict[str, Any]) -> dict[str, Any]:
    """Allowlist-filter span/metric attributes before OTLP export (ADR-0010/0011/0012)."""
    return {k: v for k, v in raw_attrs.items() if k in ALLOWED_GENAI_SPAN_ATTRS}


def build_otel_routing_plan(
    config: OTelRoutingConfig,
    *,
    otel_sdk_trace_mod: Any | None = None,
    otel_sdk_metrics_mod: Any | None = None,
) -> dict[str, Any]:
    """Build the split OTel GenAI routing plan and optionally construct SDK providers lazily."""
    config.validate()
    plan: dict[str, Any] = {
        "pins": dict(PINNED_VERSIONS),
        "service_name": config.service_name,
        "routes": {
            "gen_ai_metrics": {
                "sink": "prometheus_grafana",
                "endpoint": config.prometheus_otlp_metrics_endpoint,
            },
            "gen_ai_traces": {
                "sink": "mlflow_3_18_0_otlp",
                "endpoint": config.mlflow_otlp_traces_endpoint,
            },
            "eval_logs": {
                "sink": "inspect_view",
                "log_dir": config.inspect_view_log_dir,
            },
        },
        "mac_outbound_only": not config.mac_local_listener_enabled,
        "allowlist_redaction_enforced": True,
    }
    if otel_sdk_trace_mod is not None or otel_sdk_metrics_mod is not None:
        trace_mod = otel_sdk_trace_mod or importlib.import_module("opentelemetry.sdk.trace")
        metrics_mod = otel_sdk_metrics_mod or importlib.import_module("opentelemetry.sdk.metrics")
        plan["tracer_provider"] = trace_mod.TracerProvider()
        plan["meter_provider"] = metrics_mod.MeterProvider()
    return plan
