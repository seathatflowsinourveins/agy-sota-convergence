package agy.zero_self_invention

import rego.v1

# Declarative OSI OPA Rego v1 policy enforcing AGY Layer-A zero-self-invention,
# bounded 12-ADR governance (ADR-0001..ADR-0012, zero ADR-0013), monotonic debt
# ratchets, retired wrapper bans (with aliases), and MAC_BROKER_PORTS=0 /
# loopback-only hygiene. Fails closed on missing/malformed inputs.

valid_adr_ids := {
	"ADR-0001", "ADR-0002", "ADR-0003", "ADR-0004", "ADR-0005", "ADR-0006",
	"ADR-0007", "ADR-0008", "ADR-0009", "ADR-0010", "ADR-0011", "ADR-0012",
}

retired_wrappers := {
	"oh-my-claudecode",
	"oh-my-codex",
	"oh-my-openagent",
	"oh-my-opencode",
	"oh-my-antigravity",
	"omc",
	"omx",
	"omo",
	"ruflo",
	"claude-flow",
	"hcom",
	"bmad-method",
	"harbor",
	"openclaw",
}

forbidden_broker_ports := {4001, 4002, 7496, 7497, 8796, 8798, 9223}

normalize_pkg(name) := lower(regex.replace(trim_space(name), `[-_.]+`, "-"))

default allow := false

required_input_valid if {
	is_array(input.adr_ids)
	is_array(input.adapters)
	is_number(input.previous_ratchet_cap)
	is_object(input.previous_max_loc)
	is_object(input.debt_register)
	is_number(input.debt_register.ratchet_cap)
	is_array(input.debt_register.runners)
	is_object(input.file_loc)
	is_array(input.dependencies)
	is_array(input.bound_ports)
	is_array(input.bind_hosts)
	every entry in input.adapters {
		is_string(entry.path)
		is_string(entry.adr)
		is_array(entry.upstream_winners)
	}
	every runner in input.debt_register.runners {
		is_string(runner.path)
		is_number(runner.max_loc)
		is_number(input.file_loc[runner.path])
	}
}

allow if {
	required_input_valid
	count(deny) == 0
}

deny contains "missing or malformed required OPA input schema" if {
	not required_input_valid
}

deny contains msg if {
	some adr in input.adr_ids
	not adr in valid_adr_ids
	msg := sprintf("ADR outside bounded ADR-0001..ADR-0012 ledger prohibited: %s", [adr])
}

deny contains msg if {
	some entry in input.adapters
	wins := object.get(entry, "upstream_winners", [])
	count(wins) == 0
	msg := sprintf("adapter missing upstream_winners: %s", [object.get(entry, "path", "<unknown>")])
}

deny contains msg if {
	some entry in input.adapters
	adr := object.get(entry, "adr", "<missing>")
	not adr in valid_adr_ids
	msg := sprintf("adapter %s cites invalid ADR: %s", [object.get(entry, "path", "<unknown>"), adr])
}

deny contains msg if {
	reg := input.debt_register
	reg.ratchet_cap > 5
	msg := sprintf("AGY debt register ratchet_cap exceeded ceiling 5: %d", [reg.ratchet_cap])
}

deny contains msg if {
	reg := input.debt_register
	reg.ratchet_cap > input.previous_ratchet_cap
	msg := sprintf("AGY debt register ratchet_cap increased: %d > %d", [reg.ratchet_cap, input.previous_ratchet_cap])
}

deny contains msg if {
	reg := input.debt_register
	count(reg.runners) != reg.ratchet_cap
	msg := sprintf("AGY debt register runners (%d) violate zero-slack ratchet_cap (%d)", [count(reg.runners), reg.ratchet_cap])
}

deny contains msg if {
	runner_paths := {r.path | some r in input.debt_register.runners}
	count(runner_paths) != count(input.debt_register.runners)
	msg := "AGY debt register contains duplicate runner paths"
}

deny contains msg if {
	some path, prev_max in input.previous_max_loc
	not path in {r.path | some r in input.debt_register.runners}
	object.get(input.file_loc, path, 0) > 0
	msg := sprintf("AGY previously frozen runner still exists on disk but missing from register: %s (prev max_loc=%d)", [path, prev_max])
}

deny contains msg if {
	some runner in input.debt_register.runners
	prev_max := input.previous_max_loc[runner.path]
	runner.max_loc > prev_max
	msg := sprintf("AGY debt runner %s raised max_loc: %d > %d", [runner.path, runner.max_loc, prev_max])
}

deny contains msg if {
	some runner in input.debt_register.runners
	not is_number(input.previous_max_loc[runner.path])
	msg := sprintf("AGY debt register admitted unapproved runner: %s", [runner.path])
}

deny contains msg if {
	some runner in input.debt_register.runners
	actual := input.file_loc[runner.path]
	actual > runner.max_loc
	msg := sprintf("AGY debt runner %s exceeded max_loc %d: %d", [runner.path, runner.max_loc, actual])
}

deny contains msg if {
	some dep in input.dependencies
	normalize_pkg(dep) in retired_wrappers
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
