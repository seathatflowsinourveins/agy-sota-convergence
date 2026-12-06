"""Drop-in V1.1 consumer for Marimo 0.26.0 + DuckDB 2.0.1 research notebooks (ADR-0011).

Pins:
- marimo==0.26.0 (single owning layer L9; cooldown preserved, 0.26.1 clears 2026-12-10)
- duckdb==2.0.1 (latest; isolated from inspect-scout which caps duckdb>=1.4.0,<2)
"""

from __future__ import annotations

import importlib
from dataclasses import dataclass
from typing import Any

PINNED_VERSIONS: dict[str, str] = {
    "marimo": "0.26.0",
    "duckdb": "2.0.1",
}

ISOLATED_CONFLICTS: dict[str, str] = {
    "inspect-scout": "duckdb>=1.4.0,<2 conflicts with duckdb==2.0.1; keep inspect-scout isolated."
}


@dataclass(frozen=True)
class ResearchBaseConfig:
    """Reactive Marimo + DuckDB local research notebook settings."""

    notebook_path: str
    duckdb_path: str = ":memory:"
    read_only: bool = True

    def validate(self) -> None:
        if not self.notebook_path.endswith(".py") or self.notebook_path.startswith("/"):
            raise ValueError(
                f"notebook_path must be a repo-relative .py file: {self.notebook_path!r}"
            )
        if ".." in self.notebook_path.split("/"):
            raise ValueError(f"notebook_path must not traverse parent dirs: {self.notebook_path!r}")


def check_research_env_isolation(requested_specs: list[str]) -> list[str]:
    """Ensure duckdb==2.0.1 research notebooks stay isolated from duckdb<2 tools (inspect-scout)."""
    normalized = [s.strip().lower() for s in requested_specs if s.strip()]
    has_duckdb_v2 = any(s.startswith("duckdb==2.") for s in normalized)
    has_scout = any(
        s.startswith("inspect-scout") or s.startswith("inspect_scout") for s in normalized
    )
    if has_duckdb_v2 and has_scout:
        return [ISOLATED_CONFLICTS["inspect-scout"]]
    return []


def build_research_session(
    config: ResearchBaseConfig,
    *,
    marimo_mod: Any | None = None,
    duckdb_mod: Any | None = None,
) -> dict[str, Any]:
    """Bind Marimo and DuckDB lazily inside an isolated research environment."""
    config.validate()
    marimo = marimo_mod or importlib.import_module("marimo")
    duckdb = duckdb_mod or importlib.import_module("duckdb")
    conn = duckdb.connect(config.duckdb_path, read_only=config.read_only)
    return {
        "pins": dict(PINNED_VERSIONS),
        "notebook_path": config.notebook_path,
        "marimo_app_factory": getattr(marimo, "App", None),
        "duckdb_connection": conn,
    }
