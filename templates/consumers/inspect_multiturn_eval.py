"""Drop-in V1.1 consumer for Inspect AI multi-turn evaluation + Inspect View (ADR-0011).

Pins:
- inspect-ai==0.3.292 (cooldown preserved; 0.3.295 clears 2026-12-11)
- inspect-harbor==1.0.0 (optional on-demand Harbor bridge)

Role: Multi-turn behavioral evaluation with native Inspect View log inspection.
"""

from __future__ import annotations

import importlib
from dataclasses import dataclass
from typing import Any

PINNED_VERSIONS: dict[str, str] = {
    "inspect-ai": "0.3.292",
    "inspect-harbor": "1.0.0",
}


@dataclass(frozen=True)
class MultiTurnEvalSpec:
    """Declarative Inspect AI multi-turn evaluation specification."""

    task_name: str
    log_dir: str = "logs/inspect"
    model: str = "mockllm/model"
    max_turns: int = 4
    use_harbor_sandbox: bool = False

    def validate(self) -> None:
        if not self.task_name.strip():
            raise ValueError("task_name must be non-empty")
        if self.log_dir.startswith("/") or ".." in self.log_dir.split("/"):
            raise ValueError(f"log_dir must be a safe repo-relative path: {self.log_dir!r}")
        if not (1 <= self.max_turns <= 32):
            raise ValueError(f"max_turns out of bounds (1..32): {self.max_turns}")


def build_inspect_view_command(spec: MultiTurnEvalSpec) -> list[str]:
    """Return the exact Inspect View CLI invocation bound to loopback 127.0.0.1."""
    spec.validate()
    return [
        "uv",
        "run",
        "--group",
        "eval",
        "inspect",
        "view",
        "--log-dir",
        spec.log_dir,
        "--host",
        "127.0.0.1",
    ]


def build_multiturn_task(
    spec: MultiTurnEvalSpec,
    samples: list[dict[str, str]],
    *,
    inspect_mod: Any | None = None,
) -> dict[str, Any]:
    """Construct an Inspect AI Task lazily without requiring inspect-ai in main install."""
    spec.validate()
    if not samples:
        raise ValueError("samples must contain at least one multi-turn evaluation case")

    mod = inspect_mod or importlib.import_module("inspect_ai")
    task_obj = mod.Task(
        dataset=samples,
        name=spec.task_name,
        message_limit=spec.max_turns * 2,
    )
    return {
        "pins": dict(PINNED_VERSIONS),
        "task_name": spec.task_name,
        "model": spec.model,
        "log_dir": spec.log_dir,
        "view_command": build_inspect_view_command(spec),
        "harbor_bridge_enabled": spec.use_harbor_sandbox,
        "task": task_obj,
    }
