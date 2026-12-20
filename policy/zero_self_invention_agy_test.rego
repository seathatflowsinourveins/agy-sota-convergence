package agy.zero_self_invention_test

import rego.v1

import data.agy.zero_self_invention as zsi

base_input := {
	"adr_ids": ["ADR-0001", "ADR-0006", "ADR-0010", "ADR-0012"],
	"adapters": [
		{"path": "scripts/verify_manifest.py", "adr": "ADR-0012", "upstream_winners": ["l10_manifest_v2_verifier_stdlib"]},
		{"path": "scripts/audit_ecosystem_hygiene.py", "adr": "ADR-0010", "upstream_winners": ["l8_gitleaks"]},
	],
	"debt_register": {
		"ratchet_cap": 5,
		"runners": [
			{"path": "scripts/verify_manifest.py", "max_loc": 2746},
			{"path": "plugins/agy-sota-practice/skills/cross-session-handoff/scripts/dispatch_route.py", "max_loc": 2401},
			{"path": "scripts/audit_ecosystem_hygiene.py", "max_loc": 886},
			{"path": "plugins/agy-sota-practice/skills/cross-session-handoff/scripts/seal_checkpoint.py", "max_loc": 422},
			{"path": "scripts/evaluate_skills.py", "max_loc": 386},
		],
	},
	"file_loc": {
		"scripts/verify_manifest.py": 2746,
		"plugins/agy-sota-practice/skills/cross-session-handoff/scripts/dispatch_route.py": 2401,
		"scripts/audit_ecosystem_hygiene.py": 886,
		"plugins/agy-sota-practice/skills/cross-session-handoff/scripts/seal_checkpoint.py": 422,
		"scripts/evaluate_skills.py": 386,
	},
	"dependencies": ["opa", "ruff", "ast-grep", "gitleaks"],
	"bound_ports": [],
	"bind_hosts": ["127.0.0.1"],
}

test_valid_agy_baseline_allows if {
	zsi.allow with input as base_input
	count(zsi.deny) == 0 with input as base_input
}

test_adr_0013_sprawl_denied if {
	bad := json.patch(base_input, [{"op": "add", "path": "/adr_ids/-", "value": "ADR-0013"}])
	not zsi.allow with input as bad
	some msg in zsi.deny with input as bad
	contains(msg, "ADR-0013")
}

test_adapter_missing_upstream_denied if {
	bad := json.patch(base_input, [{"op": "replace", "path": "/adapters/0/upstream_winners", "value": []}])
	not zsi.allow with input as bad
}

test_ratchet_cap_increase_denied if {
	bad := json.patch(base_input, [{"op": "replace", "path": "/debt_register/ratchet_cap", "value": 6}])
	not zsi.allow with input as bad
}

test_runner_loc_growth_denied if {
	bad := json.patch(base_input, [{"op": "replace", "path": "/file_loc/scripts~1verify_manifest.py", "value": 2747}])
	not zsi.allow with input as bad
}

test_retired_wrapper_denied if {
	bad := json.patch(base_input, [{"op": "add", "path": "/dependencies/-", "value": "ruflo"}])
	not zsi.allow with input as bad
}

test_broker_port_denied if {
	bad := json.patch(base_input, [{"op": "add", "path": "/bound_ports/-", "value": 9223}])
	not zsi.allow with input as bad
}

test_non_loopback_bind_denied if {
	bad := json.patch(base_input, [{"op": "replace", "path": "/bind_hosts/0", "value": "0.0.0.0"}])
	not zsi.allow with input as bad
}
