"""Drop-in V1.1 consumer for Inspect AI multi-turn evaluation + Inspect View (ADR-0011).

Pins:
- inspect-ai==0.3.292 (cooldown preserved; GHSA-842h-2m37-r4xw affects < 0.3.297 incl. 0.3.292 and skipped 0.3.295 — trusted/offline datasets in isolated containers only until 0.3.297 clears 2026-12-16T21:02Z)
- Standalone harbor==0.27.0 and inspect-harbor==1.0.0 retired 2026-12-08 (Delete-to-Add; Inspect AI covers multi-turn evaluation).

Role: Multi-turn behavioral evaluation with native Inspect View log inspection.
Note: Share `[dependency-groups].eval` on Python 3.13/3.14 (<3.15) when co-installing `dspy==3.5.0` (`dspy.GEPA`).
"""

from __future__ import annotations

import importlib
from dataclasses import dataclass
from typing import Any

PINNED_VERSIONS: dict[str, str] = {
    "inspect-ai": "0.3.292",
}


@dataclass(frozen=True)
class MultiTurnEvalSpec:
    """Declarative Inspect AI multi-turn evaluation specification."""

    task_name: str
    log_dir: str = "logs/inspect"
    model: str = "mockllm/model"
    max_turns: int = 4

    def validate(self) -> None:
        if not self.task_name.strip():
            raise ValueError("task_name must be non-empty")
        if not self.model.strip():
            raise ValueError("model must be non-empty")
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
    inspect_dataset_mod: Any | None = None,
) -> dict[str, Any]:
    """Construct an Inspect AI Task lazily without requiring inspect-ai in main install."""
    spec.validate()
    if not samples:
        raise ValueError("samples must contain at least one multi-turn evaluation case")

    mod = inspect_mod or importlib.import_module("inspect_ai")
    dataset_mod = inspect_dataset_mod or getattr(mod, "dataset", None)
    if dataset_mod is None:
        dataset_mod = importlib.import_module("inspect_ai.dataset")

    sample_cls = getattr(dataset_mod, "Sample", None)
    if sample_cls is None:
        raise RuntimeError(
            "inspect_ai.dataset.Sample missing; "
            "pin inspect-ai==0.3.292 in [dependency-groups].eval."
        )

    sample_objects: list[Any] = []
    for idx, item in enumerate(samples):
        if not isinstance(item, dict) or "input" not in item:
            raise ValueError(f"Sample at index {idx} must be a dict containing 'input'")
        sample_objects.append(
            sample_cls(
                input=item["input"],
                target=item.get("target", ""),
            )
        )

    task_obj = mod.Task(
        dataset=sample_objects,
        model=spec.model,
        name=spec.task_name,
        message_limit=spec.max_turns * 2,
    )
    return {
        "pins": dict(PINNED_VERSIONS),
        "task_name": spec.task_name,
        "model": spec.model,
        "log_dir": spec.log_dir,
        "view_command": build_inspect_view_command(spec),
        "samples": sample_objects,
        "task": task_obj,
    }
