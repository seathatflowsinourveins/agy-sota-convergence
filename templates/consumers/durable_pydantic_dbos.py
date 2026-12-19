"""Drop-in V1.1 consumer for typed durable workflows (pydantic-ai==2.81.0 + dbos==3.7.0).

Codifies ADR-0008 execution-lane separation:
- interactive work -> native account tools (AGY / Claude Code / Codex / Orca)
- batch workloads -> raw official provider SDKs (OpenAI / Anthropic / Google GenAI)
- typed durable workflows -> pydantic-ai==2.81.0 + dbos==3.7.0 (DBOSDurability)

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
    "pydantic-ai": "2.81.0",
    "pydantic-ai-slim": "2.81.0",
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
_SAFE_EXTRA_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
_SAFE_VER_CLAUSES_RE = re.compile(
    r"^\(?((?:===|==|~=|>=|<=|!=|>|<)[a-z0-9!.*+-]+(?:,(?:===|==|~=|>=|<=|!=|>|<)[a-z0-9!.*+-]+)*)\)?$"
)
_MCP_COMPACT_RE = re.compile(r"^mcp(?:\[[^\[\]]*\])?(.*)$")
_MCP_V2_CLAUSE_RE = re.compile(r"^(?:===|==|~=|>=|>)(?:v|0!)?0*2(?:\.[0-9*].*)?$")
_EDGAR_COMPACT_RE = re.compile(r"^edgartools(?:\[([^\[\]]*)\])?([^@;\[\]]*?)(?:\[([^\[\]]*)\])?$")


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


def _compact_pep508_head(spec: str) -> str:
    no_comment = re.split(r"(?:^|\s)#", spec.strip().lower(), maxsplit=1)[0]
    compact = re.sub(r"\s+", "", no_comment.split(";", 1)[0])
    if (rbr := compact.rfind("]")) != -1:
        return compact[: rbr + 1] + compact[rbr + 1 :].split("@", 1)[0]
    return compact.split("@", 1)[0]


def _is_mcp_v2_or_bare(spec: str) -> bool:
    compact = _compact_pep508_head(spec)
    if (m := _MCP_COMPACT_RE.fullmatch(compact)) is None:
        return False
    rest = m.group(1)
    if not rest:
        return True
    if rest.startswith("(") and rest.endswith(")"):
        rest = rest[1:-1]
    if not rest or (rest[0] not in "=!<>" and not rest.startswith("~=")):
        return False
    return any(_MCP_V2_CLAUSE_RE.fullmatch(c) is not None for c in rest.split(","))


def _parse_edgartools_ai(spec: str) -> str | None:
    compact = _compact_pep508_head(spec)
    if (m := _EDGAR_COMPACT_RE.fullmatch(compact)) is None:
        return None
    raw_extras = m.group(1) or m.group(3) or ""
    ver_raw = m.group(2)
    if ver_raw:
        inner = ver_raw[1:-1] if ver_raw.startswith("(") and ver_raw.endswith(")") else ver_raw
        if not (inner and (inner[0] in "=!<>" or inner.startswith("~="))):
            return None
    extras = [p for p in raw_extras.split(",") if p]
    if "ai" not in extras:
        return None
    safe_extras = [e for e in extras if _SAFE_EXTRA_RE.fullmatch(e)]
    ver_m = _SAFE_VER_CLAUSES_RE.fullmatch(ver_raw) if ver_raw else None
    ver_clean = ver_m.group(1) if ver_m else ""
    return f"edgartools[{','.join(safe_extras)}]{ver_clean}"


def check_optional_package_isolation(requested_specs: list[str]) -> list[str]:
    """Reject known incompatible optional packages inside a shared mcp==2.3.0 environment."""
    normalized = [spec.strip().lower() for spec in requested_specs if spec.strip()]
    has_mcp_v2 = any(_is_mcp_v2_or_bare(spec) for spec in normalized)
    edgar_matches = [
        safe for spec in normalized if (safe := _parse_edgartools_ai(spec)) is not None
    ]
    errors: list[str] = []
    if has_mcp_v2 and edgar_matches:
        conflict = ISOLATED_CONFLICTS["edgartools[ai]"]
        errors.append(
            f"Incompatible optional specs in one venv: {edgar_matches[0]} "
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
            "pin pydantic-ai==2.81.0 and dbos==3.7.0 (DBOSAgent is deprecated)."
        )

    dbos_cls = getattr(dbos_runtime, "DBOS", None)
    if dbos_cls is None:
        raise RuntimeError(
            "dbos.DBOS missing; pin dbos==3.7.0 alongside pydantic-ai==2.81.0 in [dependency-groups].cloud."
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
