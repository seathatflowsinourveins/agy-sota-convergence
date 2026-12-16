"""Drop-in V1.1 consumer for typed durable workflows (pydantic-ai==2.79.0 + dbos==3.7.0).

Codifies ADR-0008 execution-lane separation:
- interactive work -> native account tools (AGY / Claude Code / Codex / Orca)
- batch workloads -> raw official provider SDKs (OpenAI / Anthropic / Google GenAI)
- typed durable workflows -> pydantic-ai==2.79.0 + dbos==3.7.0 (DBOSDurability)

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
    "pydantic-ai": "2.79.0",
    "pydantic-ai-slim": "2.79.0",
    "dbos": "3.7.0",
    "mcp": "2.3.0",
}

ISOLATED_CONFLICTS: dict[str, dict[str, str]] = {
    "edgartools[ai]": {
        "measured_version": "6.6.0",
        "published_utc": "2026-12-10T13:46:22Z",
        "prior_measured_version": "6.5.0",
        "prior_published_utc": "2026-11-30T01:35:26Z",
        "constraint": "mcp<2.0.0,>=1.28.1",
        "conflicts_with": "mcp==2.3.0",
        "remediation": "Keep edgartools[ai] (6.5.0 / 6.6.0) in a dedicated isolated venv.",
    }
}

_SAFE_WORKFLOW_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{7,127}$")
_MCP_V2_OR_BARE_RE = re.compile(
    r"^mcp(?:\s*\[[^\[\]]*\])?"
    r"(?:(?:\s*;.*)?$|"
    r"(?=(?:[^;]*,\s*|\s*\(?\s*)(?:===|==|~=|>=|>)\s*(?:v|0!)?0*2(?:\.[0-9*]|[^0-9.]|$))"
    r"\s*\(?\s*(?:===|==|~=|>=|<=|!=|>|<)[^;]*(?:\s*;.*)?$)"
)
_EDGARTOOLS_SPEC_RE = re.compile(
    r"^edgartools(?:\s*\[([^\[\]]*)\])?"
    r"(?:\s*\(?\s*(?:===|==|~=|>=|<=|!=|>|<)[^\[\];@#]*(?:\s*\[([^\[\]]*)\])?)?"
    r"(?:[^a-z0-9_.\[\]-].*|$)"
)
_EDGAR_SAFE_SUMMARY_RE = re.compile(
    r"^edgartools(?:\s*\[[^\[\]]*\])?"
    r"(?:\s*(?:===|==|~=|>=|<=|!=|>|<)\s*[a-z0-9!.*+-]+"
    r"(?:\s*,\s*(?:===|==|~=|>=|<=|!=|>|<)\s*[a-z0-9!.*+-]+)*)?"
    r"(?:\s*\[[^\[\]]*\])?"
)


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


def _has_edgartools_ai(spec: str) -> bool:
    if (m := _EDGARTOOLS_SPEC_RE.fullmatch(spec)) is None:
        return False
    extras = m.group(1) or m.group(2) or ""
    return "ai" in {part.strip() for part in extras.split(",") if part.strip()}


def check_optional_package_isolation(requested_specs: list[str]) -> list[str]:
    """Reject known incompatible optional packages inside a shared mcp==2.3.0 environment."""
    normalized = [spec.strip().lower() for spec in requested_specs if spec.strip()]
    has_mcp_v2 = any(_MCP_V2_OR_BARE_RE.fullmatch(spec) is not None for spec in normalized)
    edgar_matches = [spec for spec in normalized if _has_edgartools_ai(spec)]
    errors: list[str] = []
    if has_mcp_v2 and edgar_matches:
        conflict = ISOLATED_CONFLICTS["edgartools[ai]"]
        summary_m = _EDGAR_SAFE_SUMMARY_RE.match(edgar_matches[0])
        safe_spec = summary_m.group(0).strip() if summary_m else "edgartools[ai]"
        errors.append(
            f"Incompatible optional specs in one venv: {safe_spec} "
            f"requires {conflict['constraint']}, "
            f"incompatible with {conflict['conflicts_with']}. {conflict['remediation']}"
        )
    return errors


def bind_pydantic_dbos_agent(
    config: DurableWorkflowConfig,
    *,
    instructions: str,
    pydantic_ai_mod: Any | None = None,
    dbos_durable_mod: Any | None = None,
    dbos_mod: Any | None = None,
    launch_dbos: bool = True,
) -> dict[str, Any]:
    """Bind a PydanticAI Agent to DBOSDurability and wire DBOS workflow durability lazily.

    Callers in offline unit tests may pass stub modules via ``pydantic_ai_mod``,
    ``dbos_durable_mod``, and ``dbos_mod``; live ``cloud`` venv callers omit them
    to import lazily inside the isolated ``cloud`` environment.
    """
    config.validate()
    pai = pydantic_ai_mod or importlib.import_module("pydantic_ai")
    dbos_exec = dbos_durable_mod or importlib.import_module("pydantic_ai.durable_exec.dbos")
    dbos_runtime = dbos_mod or importlib.import_module("dbos")

    durability_cls = getattr(dbos_exec, "DBOSDurability", None)
    if durability_cls is None:
        raise RuntimeError(
            "pydantic_ai.durable_exec.dbos.DBOSDurability missing; "
            "pin pydantic-ai==2.79.0 and dbos==3.7.0 (DBOSAgent is deprecated)."
        )

    dbos_cls = getattr(dbos_runtime, "DBOS", None)
    if dbos_cls is None:
        raise RuntimeError(
            "dbos.DBOS missing; pin dbos==3.7.0 alongside pydantic-ai==2.79.0 in [dependency-groups].cloud."
        )

    dbos_config: dict[str, str] = {
        "name": config.workflow_name,
        "system_database_url": config.sqlite_url,
    }
    dbos_instance = dbos_cls(config=dbos_config)

    durability = durability_cls(name=config.workflow_name)
    agent = pai.Agent(
        config.model_id,
        instructions=instructions,
        name=config.workflow_name,
        capabilities=[durability],
    )

    @dbos_cls.workflow(name=f"{config.workflow_name}.run")
    async def run_durable_agent(prompt: str, **run_kwargs: Any) -> Any:
        return await agent.run(prompt, **run_kwargs)

    if launch_dbos:
        dbos_cls.launch()

    return {
        "lane": "typed_durable",
        "pins": dict(PINNED_VERSIONS),
        "workflow_name": config.workflow_name,
        "sqlite_url": config.sqlite_url,
        "dbos_config": dbos_config,
        "dbos": dbos_instance,
        "dbos_launched": launch_dbos,
        "launch": dbos_cls.launch,
        "agent": agent,
        "durability": durability,
        "workflow": run_durable_agent,
    }
