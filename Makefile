SHELL := /bin/bash

.PHONY: check seal sync-plugin audit docs docs-serve sbom skill-eval clean

check:
	bash scripts/check.sh

seal:
	python3 scripts/verify_manifest.py --seal
	python3 scripts/verify_manifest.py --verify
	python3 scripts/verify_manifest.py --verify

sync-plugin:
	mkdir -p plugins/agy-sota-practice/scripts plugins/agy-sota-practice/workflows plugins/agy-sota-practice/templates
	cp .agents/scripts/pre_tool_fail_closed.py plugins/agy-sota-practice/scripts/pre_tool_fail_closed.py
	cp .agents/scripts/cross_session_hooks.py plugins/agy-sota-practice/scripts/cross_session_hooks.py
	chmod 0755 plugins/agy-sota-practice/scripts/pre_tool_fail_closed.py plugins/agy-sota-practice/scripts/cross_session_hooks.py
	cp .agents/schemas/handoff_packet.schema.json plugins/agy-sota-practice/templates/handoff_packet.schema.json
	cp .agents/templates/permissions.baseline.json plugins/agy-sota-practice/templates/permissions.baseline.json
	cp .agents/templates/sidecar.scheduled.json plugins/agy-sota-practice/templates/sidecar.scheduled.json
	cp .agents/templates/sidecar.relay.json plugins/agy-sota-practice/templates/sidecar.relay.json
	cp workflows/workflow.json plugins/agy-sota-practice/workflows/workflow.json
	cp workflows/sota_convergence_audit.py plugins/agy-sota-practice/workflows/sota_convergence_audit.py

audit:
	python3 scripts/audit_ecosystem_hygiene.py --json --strict

docs:
	zensical build --clean --strict

docs-serve:
	zensical serve

sbom:
	@set -euo pipefail; \
	cd -P .; \
	tmp_dir=$$(mktemp -d); \
	trap 'rm -rf "$$tmp_dir"' EXIT; \
	python3 -c 'import re, sys, tomllib; from pathlib import Path; d = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8")); pins = [str(x).strip() for x in d.get("project", {}).get("dependencies", [])]; [pins.extend(str(x).strip() for x in v) for _, v in sorted(d.get("dependency-groups", {}).items())]; pin_re = re.compile(r"^[A-Za-z0-9._-]+(?:\[[A-Za-z0-9._,-]+\])?==[^\s,;*]+$$"); bad = [p for p in pins if not pin_re.match(p)]; (sys.exit("[ERROR] pyproject.toml declared 0 Python pins") if not pins else None); (sys.exit(f"[ERROR] Unpinned pyproject.toml specs: {bad}") if bad else None); Path(sys.argv[1]).write_text("\n".join(pins) + "\n", encoding="utf-8")' "$$tmp_dir/requirements.txt"; \
	syft dir:. --exclude './.venv/**' --exclude './.venv-*/**' --exclude './uv.lock' -o cyclonedx-json="$$tmp_dir/sbom.cdx.json"; \
	syft "file:$$tmp_dir/requirements.txt" -o cyclonedx-json="$$tmp_dir/python-pins.cdx.json"; \
	osv-scanner scan source --no-resolve -L "$$tmp_dir/sbom.cdx.json" -L "$$tmp_dir/requirements.txt"

skill-eval:
	@set -euo pipefail; \
	tmp_dir=$$(mktemp -d); \
	trap 'rm -rf "$$tmp_dir"' EXIT; \
	for skill_dir in \
	  .agents/skills/sota-convergence-audit \
	  plugins/agy-sota-practice/skills/sota-practice-audit \
	  plugins/agy-sota-practice/skills/adr-madr4-review \
	  plugins/agy-sota-practice/skills/cross-session-handoff \
	  plugins/agy-sota-practice/skills/sota-research-convergence; do \
	  skillevaluator tier1 "$$skill_dir" --no-llm --output-dir "$$tmp_dir/$$(basename "$$skill_dir")"; \
	  skillevaluator tier3 validate "$$skill_dir" --strict; \
	done; \
	if curl -fsS --max-time 2 http://127.0.0.1:11434/api/tags -o "$$tmp_dir/ollama_tags.json" 2>/dev/null; then \
	  bash scripts/check.sh --verify-ollama-models "$$tmp_dir/ollama_tags.json" nemotron-3.5-embed:8b-q8_0 embeddinggemma-2:740m-mxfp8; \
	  SKILL_EVAL_EMBEDDING_PROVIDER=openai-compatible \
	  SKILL_EVAL_EMBEDDING_BASE_URL=http://127.0.0.1:11434/v1 \
	  SKILL_EVAL_EMBEDDING_API_KEY=ollama \
	  SKILL_EVAL_EMBEDDING_MODEL=nemotron-3.5-embed:8b-q8_0 \
	  skillevaluator similarity-check . --type skill --threshold 0.75 -r cli,json -o "$$tmp_dir/sim-nemotron"; \
	  bash scripts/check.sh --verify-sim-json "$$tmp_dir/sim-nemotron" "nemotron-3.5-embed:8b-q8_0@0.75" 5; \
	  SKILL_EVAL_EMBEDDING_PROVIDER=openai-compatible \
	  SKILL_EVAL_EMBEDDING_BASE_URL=http://127.0.0.1:11434/v1 \
	  SKILL_EVAL_EMBEDDING_API_KEY=ollama \
	  SKILL_EVAL_EMBEDDING_MODEL=embeddinggemma-2:740m-mxfp8 \
	  skillevaluator similarity-check . --type skill --threshold 0.88 -r cli,json -o "$$tmp_dir/sim-gemma"; \
	  bash scripts/check.sh --verify-sim-json "$$tmp_dir/sim-gemma" "embeddinggemma-2:740m-mxfp8@0.88" 5; \
	elif [ -z "$${CI:-}" ]; then \
	  echo "[ERROR] Local Ollama http://127.0.0.1:11434 unavailable for Tier 2 similarity-check" >&2; \
	  exit 1; \
	fi

clean:
	rm -rf site .cache .ruff_cache .pytest_cache reports sbom*.json
