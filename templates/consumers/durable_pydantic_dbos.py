"""Drop-in V1.1 consumer for typed durable workflows (pydantic-ai==2.77.0 + dbos==3.7.0).

Codifies ADR-0008 execution-lane separation:
- interactive work -> native account tools (AGY / Claude Code / Codex / Orca)
- batch workloads -> raw official provider SDKs (OpenAI / Anthropic / Google GenAI)
- typed durable workflows -> pydantic-ai==2.77.0 + dbos==3.7.0 (DBOSDurability)

Optional packages stay outside the main stdlib install; upstream imports resolve lazily
via ``importlib.import_module`` only when the consumer executes inside a ``cloud`` venv.
"""

from __future__ import annotations

import importlib
import re
from dataclasses import dataclass
from typing import Any, Literal

ExecutionLane = Literal["interactive", "batch", "typed_durable"]

PINNED_VERSIONS: dict[str, str] = {
    "pydantic-ai": "2.77.0",
    "dbos": "3.7.0",
    "mcp": "2.3.0",
}

ISOLATED_CONFLICTS: dict[str, dict[str, str]] = {
    "edgartools[ai]": {
        "measured_version": "6.5.0",
        "published_utc": "2026-11-30T01:35:26Z",
        "constraint": "mcp<2.0.0,>=1.28.1",
        "conflicts_with": "mcp==2.3.0",
        "remediation": "Keep edgartools==6.5.0[ai] in a dedicated isolated venv.",
    }
}

_SAFE_WORKFLOW_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{7,127}$")


@dataclass(frozen=True)
class DurableWorkflowConfig:
    """Declarative typed durable workflow configuration (ADR-0008)."""

    workflow_name: str
    model_id: str
    sqlite_url: str = "sqlite:///dbos_local_journal.sqlite"
    idempotency_prefix: str = "wf-v11"
    allow_live_network: bool = False

    def validate(self) -> None:
        if not _SAFE_WORKFLOW_ID_RE.fullmatch(self.workflow_name):
            raise ValueError(f"Invalid workflow_name: {self.workflow_name!r}")
        if not self.model_id.strip():
            raise ValueError("model_id must be a non-empty pinned model slug or test double")
        if not self.sqlite_url.startswith(("sqlite:///", "postgresql://")):
            raise ValueError(f"Unsupported DBOS storage URL scheme: {self.sqlite_url!r}")


def select_execution_lane(
    *, interactive: bool, needs_durability: bool, batch_api: bool
) -> ExecutionLane:
    """Route workloads across the three non-overlapping ADR-0008 execution lanes."""
    if interactive and not needs_durability:
        return "interactive"
    if needs_durability:
        return "typed_durable"
    if batch_api:
        return "batch"
    return "interactive"


def check_optional_package_isolation(requested_specs: list[str]) -> list[str]:
    """Reject known incompatible optional packages inside a shared mcp==2.3.0 environment."""
    normalized = [spec.strip().lower() for spec in requested_specs if spec.strip()]
    has_mcp_v2 = any(spec.startswith("mcp==2.") for spec in normalized)
    has_edgar_ai = any(spec.startswith("edgartools") and "[ai]" in spec for spec in normalized)
    errors: list[str] = []
    if has_mcp_v2 and has_edgar_ai:
        conflict = ISOLATED_CONFLICTS["edgartools[ai]"]
        errors.append(
            f"Incompatible optional specs in one venv: edgartools=={conflict['measured_version']}[ai] "
            f"requires {conflict['constraint']}, incompatible with {conflict['conflicts_with']}. "
            f"{conflict['remediation']}"
        )
    return errors


def bind_pydantic_dbos_agent(
    config: DurableWorkflowConfig,
    *,
    instructions: str,
    pydantic_ai_mod: Any | None = None,
    dbos_durable_mod: Any | None = None,
) -> dict[str, Any]:
    """Bind a PydanticAI Agent to DBOSDurability without top-level optional imports.

    Callers in offline unit tests may pass stub modules via ``pydantic_ai_mod`` and
    ``dbos_durable_mod``; live ``cloud`` venv callers omit both to import lazily.
    """
    config.validate()
    pai = pydantic_ai_mod or importlib.import_module("pydantic_ai")
    dbos_exec = dbos_durable_mod or importlib.import_module("pydantic_ai.durable_exec.dbos")

    durability_cls = getattr(dbos_exec, "DBOSDurability", None)
    if durability_cls is None:
        raise RuntimeError(
            "pydantic_ai.durable_exec.dbos.DBOSDurability missing; "
            "pin pydantic-ai==2.77.0 and dbos==3.7.0 (DBOSAgent is deprecated)."
        )

    durability = durability_cls(name=config.workflow_name)
    agent = pai.Agent(
        config.model_id,
        instructions=instructions,
        name=config.workflow_name,
        durability=durability,
    )
    return {
        "lane": "typed_durable",
        "pins": dict(PINNED_VERSIONS),
        "workflow_name": config.workflow_name,
        "sqlite_url": config.sqlite_url,
        "agent": agent,
        "durability": durability,
    }
