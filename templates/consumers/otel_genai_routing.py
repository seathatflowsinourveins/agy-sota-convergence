"""Drop-in V1.1 consumer for OTel gen_ai.* routing (ADR-0010 / ADR-0012).

Routes telemetry cleanly across non-overlapping existing planes:
- OTel ``gen_ai.*`` metrics -> existing Prometheus / Grafana infrastructure plane
- OTel ``gen_ai.*`` traces  -> existing MLflow 3.18.0 OTLP endpoint (``127.0.0.1:5000`` on WSL)
- Evaluation sample logs    -> Inspect View (``inspect-ai==0.3.297``)

Enforces Mac outbound-only hygiene (``MAC_BROKER_PORTS=0``, zero local Mac listeners) and
pre-export allowlist redaction so prompts, raw secrets, and PII never leak into OTLP spans.
"""

from __future__ import annotations

import importlib
import weakref
from collections import OrderedDict
from collections.abc import MutableMapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

PINNED_VERSIONS: dict[str, str] = {
    "opentelemetry-api": "1.46.1",
    "opentelemetry-sdk": "1.46.1",
    "opentelemetry-exporter-otlp": "1.46.1",
    "opentelemetry-semantic-conventions": "0.67b1",
    "semantic-conventions-genai": "v0.1.0",
    "mlflow": "3.18.0",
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
    raw_attrs: dict[str, Any], *, strict_provider: bool = False
) -> dict[str, Any]:
    """Allowlist-filter span/metric attributes before OTLP export (ADR-0010/0011/0012)."""
    prov = raw_attrs.get("gen_ai.provider.name")
    if strict_provider and (not isinstance(prov, str) or not prov.strip()):
        raise ValueError(
            "OTel GenAI attributes missing required non-empty str gen_ai.provider.name"
        )
    return {k: v for k, v in raw_attrs.items() if k in ALLOWED_GENAI_SPAN_ATTRS}


_MAX_TRACKED_UNATTRIBUTED_IDS = 4096


class AllowlistRedactingSpanProcessor:
    """OTel SpanProcessor that allowlist-redacts span attributes prior to export.

    Compatible with ``opentelemetry.sdk.trace.TracerProvider.add_span_processor(...)``
    without requiring top-level OpenTelemetry SDK imports.
    """

    def __init__(
        self, next_processor: Any | None = None, *, require_provider_name: bool = False
    ) -> None:
        self._next_processor = next_processor
        self._require_provider_name = require_provider_name
        self.unattributed_spans = 0
        self._seen_unattributed_ids: OrderedDict[tuple[int, int], None] = OrderedDict()
        self._seen_unattributed_spans: weakref.WeakSet[Any] = weakref.WeakSet()

    def _span_key(self, span: Any) -> tuple[int, int] | None:
        ctx = (
            span.get_span_context()
            if hasattr(span, "get_span_context")
            else getattr(span, "context", None)
        )
        sid = getattr(ctx, "span_id", None)
        if isinstance(sid, int) and sid != 0:
            tid = getattr(ctx, "trace_id", 0)
            return (tid if isinstance(tid, int) else 0, sid)
        return None

    def _is_seen_unattributed(self, span: Any, span_key: tuple[int, int] | None) -> bool:
        if span_key is not None and span_key in self._seen_unattributed_ids:
            return True
        return span in self._seen_unattributed_spans

    def _mark_unattributed(self, span: Any, span_key: tuple[int, int] | None) -> None:
        if span_key is not None:
            self._seen_unattributed_ids[span_key] = None
            self._seen_unattributed_ids.move_to_end(span_key)
            if len(self._seen_unattributed_ids) > _MAX_TRACKED_UNATTRIBUTED_IDS:
                self._seen_unattributed_ids.popitem(last=False)
        try:
            self._seen_unattributed_spans.add(span)
        except TypeError:
            pass
        self.unattributed_spans += 1

    def _redact_span(self, span: Any) -> dict[str, Any]:
        raw = getattr(span, "_attributes", None)
        attr_name = "_attributes"
        if raw is None:
            raw = getattr(span, "attributes", None)
            attr_name = "attributes"
        raw_dict = dict(raw or {})
        span_key = self._span_key(span)
        is_genai = any(isinstance(k, str) and k.startswith("gen_ai.") for k in raw_dict)
        prov = raw_dict.get("gen_ai.provider.name")
        unattributed_genai = is_genai and (not isinstance(prov, str) or not prov.strip())
        seen_unattributed = self._is_seen_unattributed(span, span_key)
        fail_closed_strip = (
            unattributed_genai or seen_unattributed
        ) and self._require_provider_name
        redacted = (
            {} if fail_closed_strip else redact_genai_attributes(raw_dict, strict_provider=False)
        )
        keep_keys = set(redacted)
        if isinstance(raw, MutableMapping) and not getattr(raw, "_immutable", False):
            for k in list(raw):
                if k not in keep_keys:
                    del raw[k]
        elif (
            raw is not None
            and hasattr(span, attr_name)
            and any(k not in keep_keys for k in raw_dict)
        ):
            if getattr(raw, "_immutable", False):
                raw_cls: Any = type(raw)
                rebuilt = raw_cls(
                    maxlen=getattr(raw, "maxlen", None),
                    attributes=redacted,
                    immutable=True,
                    max_value_len=getattr(raw, "max_value_len", None),
                )
                setattr(span, attr_name, rebuilt)
            else:
                setattr(span, attr_name, redacted)
        if unattributed_genai or seen_unattributed:
            if unattributed_genai and not seen_unattributed:
                self._mark_unattributed(span, span_key)
            if self._require_provider_name:
                raise ValueError(
                    "OTel GenAI span missing required non-empty str gen_ai.provider.name"
                )
        return redacted

    def on_start(self, span: Any, parent_context: Any | None = None) -> None:
        if self._next_processor is not None:
            self._next_processor.on_start(span, parent_context=parent_context)

    def _on_ending(self, span: Any) -> None:
        self._redact_span(span)
        if self._next_processor is not None and hasattr(self._next_processor, "_on_ending"):
            self._next_processor._on_ending(span)

    def on_end(self, span: Any) -> None:
        self._redact_span(span)
        if self._next_processor is not None:
            self._next_processor.on_end(span)

    def shutdown(self) -> None:
        if self._next_processor is not None:
            self._next_processor.shutdown()

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        if self._next_processor is not None:
            return bool(self._next_processor.force_flush(timeout_millis))
        return True


def build_otel_routing_plan(
    config: OTelRoutingConfig,
    *,
    otel_sdk_trace_mod: Any | None = None,
    otel_sdk_metrics_mod: Any | None = None,
    downstream_span_processor: Any | None = None,
    require_provider_name: bool = True,
) -> dict[str, Any]:
    """Build the split OTel GenAI routing plan and wire allowlist-redacting SDK providers."""
    config.validate()
    redacting_processor = AllowlistRedactingSpanProcessor(
        next_processor=downstream_span_processor,
        require_provider_name=require_provider_name,
    )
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
        "span_processor": redacting_processor,
        "allowlist_redaction_enforced": False,
    }
    if otel_sdk_trace_mod is not None or otel_sdk_metrics_mod is not None:
        trace_mod: Any = otel_sdk_trace_mod or importlib.import_module("opentelemetry.sdk.trace")
        metrics_mod: Any = otel_sdk_metrics_mod or importlib.import_module(
            "opentelemetry.sdk.metrics"
        )
        tracer_provider = trace_mod.TracerProvider()
        tracer_provider.add_span_processor(redacting_processor)
        plan["tracer_provider"] = tracer_provider
        plan["meter_provider"] = metrics_mod.MeterProvider()
        plan["allowlist_redaction_enforced"] = True
    return plan
