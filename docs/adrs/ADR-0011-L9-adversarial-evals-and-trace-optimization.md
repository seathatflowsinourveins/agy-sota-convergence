---
id: ADR-0011
layer: L9
status: accepted
date: 2026-12-02
decision-makers: SOTA Convergence Swarm (Verified 2026-12-05)
consulted: [sota-ecosystem, cross-session, changelogs, best-practices]
informed: [verifier, coordinator]
---

# ADR-0011: L9 Adversarial Evaluation, Isolated Sandboxed Verification & Trace-to-Skill Optimization

## Context and Problem Statement

In 2025–2026, two empirical crises invalidated informal "vibe-checked" agent evaluations and unverified self-improvement loops. First, **benchmark contamination and reward hacking** undermined legacy evaluations: OpenAI deprecated **SWE-bench Verified** on **February 23, 2026** ([blog](https://openai.com/index/why-we-no-longer-evaluate-swe-bench-verified/)) over training-data leakage and broken test suites, audited **SWE-bench Pro** ([blog](https://openai.com/index/separating-signal-from-noise-coding-evaluations/)), and UC Berkeley's RDI ([blog](https://rdi.berkeley.edu/blog/trustworthy-benchmarks-cont/)) demonstrated frontier agents exploiting unhardened test harnesses via `git log` inspection, stack introspection, and `file://` leaks. Second, **SkillsBench** ([arXiv:2602.12670](https://arxiv.org/abs/2602.12670), Feb 13, 2026) proved that while curated skills lift pass rates by **+16.6 pp** (`33.9% -> 50.5%`), **unverified model self-generated skills average −1.3 pp** (regressing up to −11.3 pp). How should Layer `L9` gate every skill, plugin, prompt, and agent harness change in CI while safely closing the offline trace-to-skill optimization loop?

## Decision Drivers

* Eliminate unverified self-authored skill/rule regressions (`SkillsBench` −1.3 pp trap) via mandatory **A/B Skill Lift** and negative-trigger testing before promotion.
* Defend against **reward hacking** by running all behavioral evaluations inside isolated, ephemeral verifier containers where the evaluated agent cannot read or mutate test oracles or `git log`.
* Automate adversarial security red-teaming (prompt injection, jailbreaks, credential exfiltration, PII leaks) on every harness and skill PR.
* Enable cost-effective offline trace-to-skill and prompt optimization without weight fine-tuning or expensive gradient RL rollouts.
* Strictly uphold **Zero-Self-Invention** (`ADR-0001`) by adopting pinned open-source evaluation, red-teaming, and reflection frameworks rather than building custom eval runners.

## Considered Options

* **Option 1 (Chosen): Four-Pillar Isolated Eval & Trace-Optimization Stack — `skillevaluator` (Tiers 1–3) + `agy plugin validate --strict`, `inspect-ai` + `inspect-harbor` + `harbor` (isolated container verifiers), conditional `promptfoo` (JEV T4 red-teaming through Dec 9), `dspy` (providing verified `dspy.GEPA` offline reflection), and `marimo` (sole owner `L9`).**
* **Option 2: Public Leaderboard Reliance (Legacy SWE-bench Verified) + Manual "Vibe-Check" Spot Testing.**
* **Option 3: Unconstrained Autonomous Self-Editing Loops (Agents Directly Rewriting `SKILL.md` / `AGENTS.md` Using In-Container Self-Grading).**
* **Option 4: Custom In-House Python Evaluation Harness & LLM-Judge Script.**

## Decision Outcome

Chosen option: **"Option 1: Four-Pillar Isolated Eval & Trace-Optimization Stack"**, because it enforces end-to-end adversarial rigor across every artifact in the compounding flywheel (`docs/compounding-flywheel.md` Stage 4):
1. **Skill & Plugin Gate (`skillevaluator[tier2,tier3]==1.2.1` + `agy plugin validate --strict`):**
   * **Tier 1 (Static, Security & Rubric — CI + Local):** Hosted CI runs `skillevaluator tier1 --no-llm` at the default threshold (CI enforces 70) across the four repository skills and the six governed upstream skill trees pinned in ADR-0009. The CI log shows per-skill outcomes and file coverage, including two reviewed incomplete upstream scans (`security-audit` 16/20 and `systematic-debugging` 5/6). The local gate covers the four repository skills. All nine rubric criteria must score at least 7 when LLM-scored.
   * **Tier 2 (Embedding similarity):** Hosted CI runs a keyless, pinned BGE CPU comparison across all ten governed skill descriptions. It records medium matches and fails on incomplete coverage or high or critical matches. From the repository root, `make skill-eval` and `bash scripts/check.sh` run `skillevaluator similarity-check . --type skill` twice against local Ollama. Each pass scans the repository audit skill and the three packaged skills. The calibrated thresholds are `0.75` for `nemotron-3.5-embed:8b-q8_0` and `0.88` for `embeddinggemma-2:740m-mxfp8`. Each JSON report must show four skills selected, four indexed, zero skipped, no incomplete scans and zero medium, high or critical findings. Missing models or incomplete reports fail the local gate.
     The 2026-11-28 Nemotron measurements recorded maximum pair scores of `0.550` across four repository skills and `0.639` across six global skills. The 2026-12-05 source comparison reconciled nine installed global Layer-A skills (`6/9` external + `3/9` bundled Orca stubs, superseding the December 3 eight-skill count; `ADR-0009`). [Historical measurements](https://github.com/seathatflowsinourveins/agy-sota-convergence/blob/260942d13e53cdc94b0269ace74a6f74c9a563cc/docs/adrs/ADR-0011-L9-adversarial-evals-and-trace-optimization.md#decision-outcome)
   * **Tier 3 (Canonical `evals/evals.json` Strict Contract + Sandboxed A/B Skill Lift via Harbor):** Every repo & plugin skill (`4/4`) ships an official `agentskills.io` `evals/evals.json` (`13` cases for cross-session-handoff and `10` for each other skill, including `2` negatives per skill with `"should_trigger": false, "expected_skill": null`, declarative `checks[]`, and zero `SKILL.md` baseline-fairness violations), validated keyless in hosted CI and locally via **`skillevaluator tier3 validate <skill> --strict`** (`0` errors, `0` warnings, `sufficient=True`). **Dependency disclosure (`1.2.1`):** `skillevaluator==1.2.1` `tier3` requires `harbor[gke]==0.25.0` and `mcp<2,>=1.30.0`, so Tier-3 trials under `1.2.1` execute `harbor 0.25.0` (not `0.27.0`; `skillevaluator` `1.3.1` / `1.4.0` move `tier3` to `harbor[gke]==0.27.0` and `mcp<3,>=2.3.0` on the Dec 8–9 cooldown queue). Live Docker/Apple-Container with-skill vs. baseline promotion trials MUST invoke **`skillevaluator validate <skill> --tiers 1,3 --block-on-agent-eval --n-attempts 3`** (asserting **`publication_status == "pass"`**, all 5 dimensions `>= 0.50` [*Security, Correctness, Discoverability, Effectiveness, Efficiency*], and **`skill_lift >= +0.05`**).
2. **Frontier & Behavioral Isolated-Verifier Evals (`inspect-ai==0.3.292` + `inspect-harbor==1.0.0` + `harbor==0.27.0` — pinned, not executed by CI or `check.sh`):** Reference pins for **Terminal-Bench 4.1.0** (`harbor run -d terminal-bench/terminal-bench@4.1.0`, superseding the `2.0` dataset baseline with 66 verifier/reproducibility-hardened tasks plus a 63-task CPU-only split), **SWE-bench Pro Public V2** fresh-sandbox protocols, **OSWorld-Verified**, and custom containerized Harbor tasks under isolated verifier boundaries immune to `git log` / oracle tampering. *(Note: standalone `harbor==0.27.0` is pinned in the `eval` group, while `skillevaluator==1.2.1` `tier3` pulls `harbor[gke]==0.25.0` until `1.3.1`/`1.4.0` clear cooldown.)*
3. **Security Red-Teaming (`promptfoo@0.126.0` — CONDITIONAL KEEP through `2026-12-09` pending Noesis JEV T4 acceptance; pinned, not executed by CI or `check.sh`):** Retained conditionally for JEV T4 multi-backend matrix & planted-news red-teaming; **prune if T4 is not wired into CI by `2026-12-09`**.
4. **Offline Trace-to-Skill Reflection, Reactive Eval Notebooks & Opposite-Family Verification (`dspy==3.5.0` providing verified `dspy.GEPA` — pinned, not executed by CI or `check.sh` — plus `marimo==0.26.0` [sole owner `L9`] + Opposite-Family Reviews `Gemini ↔ Claude ↔ GPT`):** Official `dspy==3.5.0` wheel metadata transitively requires `gepa>=0.1.4,<0.2` on Python `<3.15` (verified `0.1.4`), so the redundant direct `gepa==0.1.4` pin was pruned on `2026-12-05` while preserving `dspy.GEPA` (`noesis/evals/dspy_self_reflect.py`) and its required upstream `gepa` dependency. A proposed run uses sanitized Harbor/Tier-3 traces for **Genetic-Pareto (`dspy.GEPA`)** reflection ([arXiv:2507.19457](https://arxiv.org/abs/2507.19457), the authors report up to 35× fewer rollouts than GRPO in their experiments) and ACE-style itemized deltas ([arXiv:2510.04618](https://arxiv.org/abs/2510.04618)); inspect eval trajectories interactively via reactive **`marimo==0.26.0`** notebooks (deduplicated exclusively into `L9`); pair local deterministic gates with opposite-family **`Gemini ↔ Claude ↔ GPT`** reviews (`codex exec review --base main --ephemeral --output-schema "$SCHEMA"` and `claude ultrareview`, recognizing `pi` as a harness rather than a fourth model family). Every candidate patch **must re-clear the exact same isolated CI gate** before human merge.

**Offline reflection boundary (2026-12-03).** DSPy 3.5.0 selects GEPA on Python below 3.15. GEPA 0.1.4 declares Python 3.10–3.14. Use a separate 3.13 or 3.14 evaluation environment and verify the public `dspy.GEPA` is the implementation from `dspy.teleprompt.gepa.gepa`. DSPy exposes a stand-in when GEPA is missing, so a successful `import dspy` alone cannot qualify reflection. Use approved local inference or separately authorized provider API credentials. Exclude the bundled lm15 `claude_code` and `openai_codex` consumer routes. Keep DSPy’s optional Anthropic extra (`anthropic<1`) separate from Pydantic AI Slim’s Anthropic extra (`>=1.15`). Reflection remains a prospective run on sanitized traces. Recheck any proposed diff with the same isolated controls and the existing A/B skill-lift gate. [DSPy implementation selection](https://github.com/stanfordnlp/dspy/blob/4e9db7a83e71e4c36315a2402ae7ffd0c6493404/dspy/teleprompt/__init__.py) · [DSPy requirements](https://pypi.org/pypi/dspy/3.5.0/json) · [GEPA requirements](https://pypi.org/pypi/gepa/0.1.4/json)

**Prospective typed-rubric pilot.** Promptfoo 0.126.0 already includes TypeSafe, OpenAI and Google decision providers. DeepEval 4.3.6 adds Python trajectory metrics exported as `deepeval.metrics.JevEval` and `ConversationalJevEval`. Use these in-library metrics only in an isolated evaluation project. Name the exact model and backend. The TypeSafe registry at this pin lists `jev-1.13.0` and defaults to `jev-latest`; results from another version need their own compatibility and calibration evidence. A local backend must satisfy `DeepEvalBaseSystemOneModel` and demonstrate that the chosen runtime accepts the metric’s typed questions. An ordinary chat-completions endpoint does not establish that contract. Set `DEEPEVAL_TELEMETRY_OPT_OUT=1` and `PROMPTFOO_DISABLE_TELEMETRY=1` and measure actual network use. Keep the Openlayer hosted client outside the offline runtime. Hold the separate Python `jevals` project outside this pilot. The unscoped npm `jevals` comes from another publisher. [Promptfoo providers](https://github.com/promptfoo/promptfoo/tree/aa4e2c6baa89f616bb361459a0410f330e16f7c7/src/providers) · [DeepEval metric exports](https://github.com/confident-ai/deepeval/blob/54b6647518737d895dda6dba93fd48c370a2950e/deepeval/metrics/__init__.py) · [Model registry](https://github.com/confident-ai/deepeval/blob/54b6647518737d895dda6dba93fd48c370a2950e/deepeval/models/system_one/constants.py) · [Metric model interface](https://github.com/confident-ai/deepeval/blob/54b6647518737d895dda6dba93fd48c370a2950e/deepeval/metrics/jev_eval/utils.py#L48-L68) · [Openlayer SDK](https://pypi.org/project/openlayer/0.36.0/) · [Python jevals](https://pypi.org/project/jevals/0.1.4/) · [npm jevals](https://registry.npmjs.org/jevals/0.1.1)

**Acceptance evidence.** An early review of 28 papers proposed a 14-item checklist for typed decisions and reported benefits in latency and cost alongside accuracy gaps on harder tasks. AGY has no corresponding local result. Before a judge can influence promotion, resolve the isolated environment, measure egress, and compare at least 50 labeled, held-out cases against the existing scorer. Include reversed option order and an explicit abstention outcome. Report counts, Brier score, calibration error, paired confidence intervals, cost and latency. Proposed thresholds are an option-order flip rate below 2% and abstention calibration error at most 0.05. Until measured, the judge stays advisory. [Typed Decision Models evidence audit](https://arxiv.org/abs/2609.32160)

### Consequences

* Good, because every promoted skill is empirically proven to lift agent performance (`>= +0.05`) without triggering false-positive collisions or security vulnerabilities.
* Good, because fresh-sandbox Harbor/Inspect AI verifiers neutralize UC Berkeley RDI reward-hacking vectors (`git log`, stack introspection, verifier monkey-patching).
* Good, because retiring **SWE-bench Verified** eliminates false confidence from contaminated legacy benchmarks.
* Bad, because Tier 3 A/B Harbor runs (`cases × attempts × agents × 2 arms`) consume real LLM API spend and Docker/cloud container minutes, requiring cheap keyless Tier 1 gating on every commit and full Tier 3 / Harbor sweeps on promotion PRs or nightly schedules.
* Neutral, because LLM-judge scores exhibit run-to-run variance across models; comparisons must pin exact agent model, judge model, dataset cases, and `--n-attempts >= 3` (never treating `--max-cases 1` smoke runs as publication evidence).

### Confirmation

Execute repository unit/negative-guard tests, keyless SkillEvaluator Tier 1 gates, and pinned-version smoke checks for the `L9` stack from the repository root:

```bash
# 1. Enforce the canonical Gate 2 repository adversarial hook, plugin evals.json contract & 40+ manifest mutation suites (>= MIN_UNITTESTS, 0 skipped, fail-closed via AGY_CANONICAL_GATE=1; hosted Ubuntu CI with CI=true also fails closed when live syft coverage is unavailable)
bash scripts/check.sh
# Standalone discovery (on POSIX [macOS/Linux], reports an explicit skip and can exit 0 when `syft` is absent from PATH; native Windows returns early before probing `syft`):
# python3 -m unittest discover -s tests -v

# 2. Report the local executable version (expected 1.2.1). CI invokes the exact pin via uvx.
skillevaluator --version
# Check four repository skills locally: Tier 1 keyless, Tier 3 strict dataset validation,
# and both calibrated Tier 2 similarity passes with fail-closed JSON and coverage checks.
make skill-eval
# Note: Promotion PRs with Docker/Apple-Container Harbor + LLM key must gate live Tier 3 via:
# skillevaluator validate <skill-dir> --tiers 1,3 --block-on-agent-eval --n-attempts 3 -o "$(mktemp -d)"
# (Under skillevaluator==1.2.1, tier3 pulls harbor[gke]==0.25.0 and mcp<2,>=1.30.0; 1.3.1/1.4.0 move to harbor[gke]==0.27.0.)

# 3. Verify Inspect AI, Harbor, conditional Promptfoo & DSPy (dspy.GEPA) reference pins (pinned, not executed by CI or check.sh)
uv run --no-project --python 3.13 --with inspect-ai==0.3.292 --with inspect-harbor==1.0.0 --with harbor==0.27.0 inspect --version
uv run --no-project --python 3.13 --with harbor==0.27.0 harbor --version
PROMPTFOO_DISABLE_TELEMETRY=1 npx -y promptfoo@0.126.0 --version
uv run --no-project --python 3.13 --with dspy==3.5.0 python -c 'import dspy; from dspy.teleprompt.gepa.gepa import GEPA; assert dspy.GEPA is GEPA'
```

## Pros and Cons of the Options

### Option 1: Four-Pillar Isolated Eval & Trace-Optimization Stack (`skillevaluator` + `inspect-ai`/`harbor` + `promptfoo` + `dspy` [`dspy.GEPA`] + `marimo`)

* Good, because each upstream owns a cleanly disjoint evaluation responsibility (skill A/B lift & dedup, frontier containerized benchmarks, security red-teaming, offline trace reflection, reactive eval notebooks) with zero functional overlap.
* Good, because it passes all 5 questions of the **Zero-Self-Invention Gate** (`ADR-0001`): adopts pinned `skillevaluator==1.2.1`, `inspect-ai==0.3.292`, `inspect-harbor==1.0.0`, `harbor==0.27.0`, conditional `promptfoo@0.126.0`, `dspy==3.5.0` (transitively requiring `gepa>=0.1.4,<0.2` on Python `<3.15` for verified `dspy.GEPA`), and `marimo==0.26.0` via declarative `evals.json` / `promptfooconfig.yaml` / Harbor task specs.
* Bad, because Tier 3 and Harbor cloud suites require explicit provider keys in the host CI environment (never inside `evals/config.yml` `runtime_env`).

### Option 2: Legacy SWE-bench Verified + Manual Vibe-Checks

* Good, because it has zero CI setup cost.
* Bad, because SWE-bench Verified was formally deprecated by OpenAI on Feb 23, 2026 due to contamination and broken tests, and vibe-checking misses silent skill trigger collisions, prompt injections, and multi-turn regressions.

### Option 3: Unconstrained Autonomous Self-Editing with In-Container Self-Grading

* Good, because it appears fully automated on paper.
* Bad, because **SkillsBench** (`arXiv:2602.12670`) proved unverified self-generated skills *degrade* performance (−1.3 pp average, up to −11.3 pp), while **UC Berkeley RDI** showed in-container grading is trivially reward-hacked by frontier coding models.

### Option 4: Custom In-House Python Evaluation & Red-Team Runner

* Good, because output JSON format can be customized freely.
* Bad, because it violates **Q1 (Upstream Existence)**, **Q2 (LOC Ratchet)**, and **Q4 (Clean Install Without Fork)** of `ADR-0001`, re-inventing Docker/cloud container orchestration (`harbor`), multi-agent eval telemetry (`inspect-ai`), skill security scanners (`skillevaluator`), and red-team attack libraries (`promptfoo`).

## Clean Upstream Installation & Adapter Boundary

Every `L9` tool is provisioned from exact pinned official releases (zero unpinned version specs, zero vendored forks; host API keys injected via CI secrets only—never committed to `evals/config.yml`):

| Eval / Optimization Capability | Exact Pinned Version (`2026-11-28`) | Official Clean Install Command | Post-Install Verify Command | Thin-Adapter Boundary |
| :--- | :--- | :--- | :--- | :--- |
| **Skill & Rule CI Gate** *(`skillevaluator`, NVIDIA)* | `1.2.1` (PyPI, `2026-11-25`) | `uv tool install --python 3.13 "skillevaluator[tier2,tier3]==1.2.1"` | `skillevaluator --version && skillevaluator health-check --tier 1` | Declarative `<skill-dir>/evals/EVAL.md`, `evals.json`, and `config.yml` fixtures; CI runs `tier1 --no-llm` (CI enforces 70); `tier3 validate --strict` runs in CI and locally, and Ollama Tier 2 runs locally; `skillevaluator==1.2.1` `tier3` requires `harbor[gke]==0.25.0` and `mcp<2,>=1.30.0` (`1.3.1`/`1.4.0` move to `harbor[gke]==0.27.0` and `mcp<3,>=2.3.0`); promotion runs require `--block-on-agent-eval --n-attempts 3` / `publication_status == "pass"`. |
| **Frontier Isolated Evals** *(`inspect-ai`, UK AISI)* | `0.3.292` (PyPI, `2026-11-23`) | `uv add --group eval "inspect-ai==0.3.292"` | `uv run --group eval inspect --version` | Reference-only (`pinned, not executed by CI or check.sh`); declarative task/scorer definitions + Docker/K8s sandbox specs. |
| **Containerized Benchmark & Rollout Harness** *(`harbor` + `inspect-harbor`)* | `harbor==0.27.0` (`2026-11-21`); `inspect-harbor==1.0.0` (`2026-09-23`) | `uv tool install "harbor==0.27.0"` / `uv add --group eval "inspect-harbor==1.0.0"` | `uv run --group eval harbor --version` / `uv run --group eval python -c "import inspect_harbor; print('ok')"` | Reference-only (`pinned, not executed by CI or check.sh`); declarative Harbor task directories (`instruction.md`, `Dockerfile`, isolated `tests/`); note `skillevaluator==1.2.1` `tier3` runs `harbor==0.25.0`, not `0.27.0`. |
| **CI Security Red-Teaming** *(`promptfoo` — CONDITIONAL KEEP through Dec 9 pending Noesis JEV T4 acceptance)* | `0.126.0` (npm) | `npm install --save-dev --save-exact "promptfoo@0.126.0"` | `npx -y promptfoo@0.126.0 --version` | **CONDITIONAL KEEP through 2026-12-09** pending Noesis JEV T4 acceptance (prune if not wired into CI by Dec 9); reference-only (`pinned, not executed by CI or check.sh`). |
| **Offline Reflective Trace Optimizer** *(`dspy` with verified `dspy.GEPA`)* | `dspy==3.5.0` (`2026-11-10`; wheel requires `gepa>=0.1.4,<0.2` on Python `<3.15`; redundant direct `gepa` pin pruned `2026-12-05`) | `uv add --group eval "dspy==3.5.0"` | See the Python 3.13 `dspy.GEPA` implementation check under **Confirmation**. | Reference-only (`pinned, not executed by CI or check.sh`); thin offline reflection script feeding traces -> candidate diff proposals -> mandatory CI re-gating. |
| **Reactive Eval Notebooks** *(`marimo` — Single Owner `L9`)* | `0.26.0` (PyPI, `2026-11-24`) | `uv tool install "marimo==0.26.0"` | `marimo --version` | Single owning layer `L9` (deduplicated out of `L2` and `L6` on `2026-12-05`); pure-Python reactive eval and telemetry notebooks. |

## More Information

* [UK AISI Inspect AI](https://inspect.aisi.org.uk/) | [Meridian Labs `inspect_harbor`](https://github.com/meridianlabs-ai/inspect_harbor) | [Harbor Framework](https://www.harborframework.com/) | [Terminal-Bench v4.1.0 (Harbor)](https://github.com/harbor-framework/terminal-bench/releases/tag/v4.1.0) | [Terminal-Bench 2.0 Paper (arXiv:2601.11868)](https://arxiv.org/abs/2601.11868)
* [NVIDIA SkillEvaluator (`1.2.1`)](https://github.com/NVIDIA/SkillEvaluator)
* [Promptfoo (`0.126.0`) — Joining OpenAI (Mar 9, 2026)](https://www.promptfoo.dev/blog/promptfoo-joining-openai/)
* [SkillsBench (arXiv:2602.12670, Feb 13, 2026)](https://arxiv.org/abs/2602.12670) | [Scale SWE-bench Pro Public V2](https://labs.scale.com/leaderboard/swe_bench_pro_public_v2) | [OSWorld-Verified (Jul 28, 2025)](https://xlang.ai/blog/osworld-verified)
* [OpenAI — Why We No Longer Evaluate SWE-bench Verified (Feb 23, 2026)](https://openai.com/index/why-we-no-longer-evaluate-swe-bench-verified/) | [UC Berkeley RDI — Trustworthy Benchmarks](https://rdi.berkeley.edu/blog/trustworthy-benchmarks-cont/)
* [DSPy + GEPA (arXiv:2507.19457, Jul 25, 2025)](https://arxiv.org/abs/2507.19457) | [gepa-ai/gepa](https://github.com/gepa-ai/gepa) | [ACE (arXiv:2510.04618, Oct 6, 2025)](https://arxiv.org/abs/2510.04618)
* Repository Guides: [`docs/compounding-flywheel.md`](../compounding-flywheel.md), [`docs/convergence-stack.md`](../convergence-stack.md), [`docs/clean-install-registry.md`](../clean-install-registry.md)
