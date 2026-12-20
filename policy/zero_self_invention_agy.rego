package agy.zero_self_invention

import rego.v1

# Declarative OSI OPA Rego v1 policy enforcing AGY Layer-A zero-self-invention,
# bounded 12-ADR governance (ADR-0001..ADR-0012, zero ADR-0013), monotonic debt
# ratchets, retired wrapper bans, and MAC_BROKER_PORTS=0 / loopback hygiene.

valid_adr_ids := {
	"ADR-0001", "ADR-0002", "ADR-0003", "ADR-0004", "ADR-0005", "ADR-0006",
	"ADR-0007", "ADR-0008", "ADR-0009", "ADR-0010", "ADR-0011", "ADR-0012",
}

retired_wrappers := {
	"oh-my-claudecode",
	"oh-my-codex",
	"oh-my-openagent",
	"oh-my-antigravity",
	"ruflo",
	"claude-flow",
	"hcom",
	"bmad-method",
	"harbor",
	"openclaw",
}

forbidden_broker_ports := {4001, 4002, 7496, 7497, 8796, 8798, 9223}

default allow := false

allow if {
	count(deny) == 0
}

deny contains msg if {
	some adr in input.adr_ids
	not adr in valid_adr_ids
	msg := sprintf("ADR outside bounded ADR-0001..ADR-0012 ledger prohibited: %s", [adr])
}

deny contains msg if {
	some entry in input.adapters
	count(entry.upstream_winners) == 0
	msg := sprintf("adapter missing upstream_winners: %s", [entry.path])
}

deny contains msg if {
	some entry in input.adapters
	not entry.adr in valid_adr_ids
	msg := sprintf("adapter %s cites invalid ADR: %s", [entry.path, entry.adr])
}

deny contains msg if {
	reg := input.debt_register
	reg.ratchet_cap > 5
	msg := sprintf("AGY debt register ratchet_cap exceeded ceiling 5: %d", [reg.ratchet_cap])
}

deny contains msg if {
	reg := input.debt_register
	count(reg.runners) > reg.ratchet_cap
	msg := sprintf("AGY debt register runners (%d) exceed ratchet_cap (%d)", [count(reg.runners), reg.ratchet_cap])
}

deny contains msg if {
	some runner in input.debt_register.runners
	actual := input.file_loc[runner.path]
	actual > runner.max_loc
	msg := sprintf("AGY debt runner %s exceeded max_loc %d: %d", [runner.path, runner.max_loc, actual])
}

deny contains msg if {
	some dep in input.dependencies
	lower(dep) in retired_wrappers
	msg := sprintf("retired wrapper prohibited in Layer-A: %s", [dep])
}

deny contains msg if {
	some port in input.bound_ports
	port in forbidden_broker_ports
	msg := sprintf("broker/CDP port prohibited under MAC_BROKER_PORTS=0: %d", [port])
}

deny contains msg if {
	some host in input.bind_hosts
	host != "127.0.0.1"
	msg := sprintf("non-loopback bind host prohibited: %s", [host])
}
