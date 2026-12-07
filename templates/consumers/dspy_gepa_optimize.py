"""Drop-in V1.1 consumer for DSPy 3.5.0 / dspy.GEPA offline optimization (ADR-0011).

Pins:
- dspy==3.5.0 (transitively requires gepa>=0.1.4,<0.2 on Python <3.15)

Enforces ADR-0011's offline reflection boundary:
1. Requires Python < 3.15 so transitive ``gepa>=0.1.4,<0.2`` resolves cleanly.
2. Verifies ``dspy.GEPA`` is the real ``dspy.teleprompt.gepa.gepa.GEPA`` implementation
   (rejecting DSPy's fallback stand-in).
3. Bans consumer-OAuth routes (``claude_code`` / ``openai_codex``) in reflection backends.
"""

from __future__ import annotations

import importlib
import sys
from dataclasses import dataclass
from typing import Any

PINNED_VERSIONS: dict[str, str] = {
    "dspy": "3.5.0",
    "transitive_gepa_spec": "gepa>=0.1.4,<0.2",
}

FORBIDDEN_REFLECTION_BACKENDS: frozenset[str] = frozenset(
    {"claude_code", "openai_codex", "openai-codex", "openai-chatgpt"}
)


@dataclass(frozen=True)
class GepaReflectionConfig:
    """Offline trace-to-prompt reflection settings."""

    backend: str
    trace_bundle_path: str
    max_metric_calls: int = 24
    require_ci_regate: bool = True

    def validate(self, python_version: tuple[int, int] | None = None) -> None:
        py_ver = python_version if python_version is not None else sys.version_info[:2]
        if py_ver >= (3, 15) or py_ver < (3, 10):
            raise RuntimeError(
                f"dspy==3.5.0 / dspy.GEPA requires Python 3.10..3.14 (got {py_ver[0]}.{py_ver[1]})"
            )
        low_backend = self.backend.strip().lower()
        if not low_backend or low_backend in FORBIDDEN_REFLECTION_BACKENDS:
            raise ValueError(f"Disallowed reflection backend: {self.backend!r}")
        if self.trace_bundle_path.startswith("/") or ".." in self.trace_bundle_path.split("/"):
            raise ValueError(f"trace_bundle_path must be repo-relative: {self.trace_bundle_path!r}")
        if not self.require_ci_regate:
            raise ValueError("Candidate patches from dspy.GEPA must re-clear isolated CI gates")


def resolve_verified_gepa(
    config: GepaReflectionConfig,
    *,
    dspy_mod: Any | None = None,
    gepa_mod: Any | None = None,
    python_version: tuple[int, int] | None = None,
) -> dict[str, Any]:
    """Verify public ``dspy.GEPA`` resolves to the real implementation, not a stand-in."""
    config.validate(python_version=python_version)
    dspy = dspy_mod or importlib.import_module("dspy")
    gepa_impl_mod = gepa_mod or importlib.import_module("dspy.teleprompt.gepa.gepa")

    public_gepa = getattr(dspy, "GEPA", None)
    impl_gepa = getattr(gepa_impl_mod, "GEPA", None)
    if public_gepa is None or impl_gepa is None or public_gepa is not impl_gepa:
        raise RuntimeError(
            "dspy.GEPA is missing or resolved to a stand-in; "
            "install dspy==3.5.0 in a Python 3.13/3.14 eval environment with gepa>=0.1.4,<0.2."
        )
    return {
        "pins": dict(PINNED_VERSIONS),
        "backend": config.backend,
        "trace_bundle_path": config.trace_bundle_path,
        "max_metric_calls": config.max_metric_calls,
        "gepa_class": public_gepa,
    }
