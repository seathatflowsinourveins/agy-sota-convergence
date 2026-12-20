---
id: ADR-0002
layer: L0
status: accepted
date: 2026-12-02
decision-makers: SOTA Convergence Swarm (Verified 2026-12-11)
consulted: [sota-ecosystem, cross-session, changelogs, best-practices]
informed: [verifier, coordinator]
---

# ADR-0002: L0 — Execution Isolation and Sandboxes (OS-Native Local + MicroVM/gVisor Cloud)

## Context and Problem Statement

Autonomous coding and research agents execute untrusted shell commands, generated code, build scripts, and third-party dependencies. Local interactive developer loops require sub-millisecond startup and direct access to local toolchains without Docker daemon friction, whereas multi-tenant cloud agent fleets, adversarial evaluations, and untrusted repository audits require hardware-level or user-space kernel isolation that shared-kernel containers cannot safely provide. How should Layer `L0` isolate agent execution cleanly without overlapping `L8` (policy evaluation) or inviting custom sandbox self-invention?

## Decision Drivers

- **Zero-Startup Local Ergonomics:** Local developer terminals must isolate filesystem mounts, sensitive credentials (`~/.ssh`, `.env`, `~/.aws`, `~/.docker`, `~/.kube`), and outbound domains with zero VM boot latency.
- **Hard Multi-Tenant Kernel Boundaries in Cloud:** Cloud execution of untrusted code must defeat container-escape and kernel-exploit vectors via hardware virtualization (Firecracker microVMs) or user-space syscall interception (gVisor) plus host-side egress firewalls.
- **Strict Layer Disjointness (`L0` vs. `L8`):** `L0` enforces kernel/OS/VM boundaries; `L8` authors and evaluates the declarative `Deny > Ask > Allow` policy rules compiled down into `L0`.
- **Fail-Safe Degradation:** When an OS sandbox primitive is unavailable (e.g., locked-down containers without unprivileged user namespaces or unsupported Windows builds), execution must degrade to interactive review rather than running silently unrestricted.
- **Zero Self-Invention:** Never wrap local interactive shells in custom Docker glue, hand-rolled `chroot` scripts, or custom seccomp profiles.

## Considered Options

1. **Option 1 (Chosen): OS-Native Local Isolation First + Adopt-on-Trigger Cloud MicroVM/gVisor Sandboxes** (`AGY` Linux kernel namespaces / macOS `sandbox-exec` Seatbelt / Windows AppContainer locally + `scripts/wsl_storage.py` hot-root preflight; qualify one isolation backend per host for a named workload).
2. **Option 2 (Rejected): Plain Docker Containers Everywhere (Local & Cloud).**
3. **Option 3 (Rejected): Custom In-House Shell Jail / Wrapper Script or Unrestricted Host Execution (`Turbo` / `--dangerously-skip-permissions`).**

## Decision Outcome

Chosen option: **Option 1 — OS-Native Local Isolation First + Adopt-on-Trigger Cloud MicroVM/gVisor Sandboxes**, because it delivers zero-latency workstation defense on macOS, Linux, and Windows while eliminating pin rot from unconsumed cloud SDKs (`e2b`, `e2b-code-interpreter`, `@e2b/code-interpreter`, `daytona`, `@daytona/sdk`, `modal`, `@cloudflare/sandbox` + `wrangler` pruned on `2026-12-05` after confirming zero live consumers; standalone `Harbor` subsequently retired `2026-12-08` and replaced by `Inspect AI` / OCI sandboxes per `ADR-0011`).

**2026-12-19 L0 Living ADR Amendment (Host isolation):**
- **Date:** `2026-12-19`
- **Evidence:** Daytona was archived on 2026-10-03 and remains excluded. The cloud SDK prune and Harbor retirement stand.
- **Consequence:** Retain AGY native isolation. For a named pilot compare Apache-2.0 `apple/container 1.8.0` (`762220b3d13518565d5388996175ecc41b05d2f7`) on Apple silicon or deferred Apache-2.0 E2B Runtime Embed (`1e612b97e5181fd9e8b671c78fe55cebf7386fc4`) on Linux/KVM. No host installation or managed substitution. Prior states remain traceable in Git.
- **Revisit condition:** A named workload passes cold start, two restores and post-exit checks on one backend per host.

**2026-12-19 L0 Living ADR Amendment (Dec 2026 Starred-Repos Watch — `apple/container`):**
- **Date:** `2026-12-19`
- **Evidence:** Primary-source GitHub API verification (`2026-12-19T04:45Z`): `apple/container` (`Apache-2.0`, `52,440` stars, release `1.8.0` published `2026-12-15`, `< 7d` cooldown — held; zero lockfile bloat).
- **Consequence:** Records `apple/container` strictly as an earned-trigger macOS OCI microVM watch alongside native OS Seatbelt/namespaces/AppContainer isolation without adding uncooled dependencies or changing Layer-A `dependencies = []`. Prior states remain traceable in Git.
- **Revisit condition:** Amend in place when `apple/container` `1.8.0+` clears 7-day cooldown and an isolated workload justifies microVM isolation over native Seatbelt.

**2026-12-11 L0 Living ADR Amendment (Mode A Technical Path-Deny & `srt` Mitigation):**
- **Date:** `2026-12-11`
- **Evidence:** Cross-plane isolation hardening audit verifying Mode A host-level technical path-deny boundaries paired with sandbox runtime (`srt`) containment for local command execution without weakening OS-native sandboxing or introducing custom shell wrappers.
- **Consequence:** Documents Mode A technical path-deny enforcement alongside `srt` isolation mitigation at `L0` (paired with `L8` `ADR-0010` policy rules) to keep restricted host directories and secret paths mechanically unreachable from sandboxed agent commands while preserving unthrottled SIM/PAPER lanes and domain-neutral Layer-A boundaries. Prior states remain traceable in Git.
- **Revisit condition:** Amend in place when AGY OS-native sandboxing or `srt` containment semantics change, or when isolated `Inspect AI` / OCI cloud microVM trials start.

**2026-12-08 Cross-Plane SOTA Charter Living ADR Amendment (Domain-Neutral Layer-A & Unthrottled SIM/PAPER Lanes):**
- **Date:** `2026-12-08`
- **Evidence:** Owner `2026-12-08` Cross-Plane SOTA Charter propagation and `L0` isolation verification (`tests/test_hooks_and_handoff.py`, `bash scripts/check.sh`).
- **Consequence:** Keeps Layer-A `L0` strictly domain-neutral while guaranteeing **unthrottled sandboxed SIM/PAPER experimental lanes**—OS-native sandboxes (`macOS Seatbelt`, Linux namespaces, Windows AppContainer) isolate credentials and network egress without gating or throttling non-production SIM/PAPER experiments; irreducible human gates (login/credentials, real-capital LIVE orders, destructive restarts, OS UAC, physical consent) apply solely at irreversible host/live boundaries (`ADR-0001`/`ADR-0010`). Prior states remain traceable in Git.
- **Revisit condition:** Amend in place when isolated `Inspect AI` / OCI cloud microVM trials start (standalone `Harbor` retired `2026-12-08` under `ADR-0011`) or AGY changes OS-native sandbox isolation semantics.

### Consequences

- **Good:** Zero startup latency locally across Linux (native kernel namespaces), macOS (`sandbox-exec` Seatbelt SBPL), and Windows 11 24H2+ (AppContainer process security environments, AGY App `v2.15.1` / CLI `v1.2.17`); automatic credential blocking (`.env`, `~/.ssh`, `~/.docker`, `~/.kube`, `~/_netrc`, `~/.git-credentials`) and zero outbound network except `read_url`-derived `AllowedDomains`.
- **Good:** Native isolation avoids unused vendor SDKs. Apply the five-question gate before any isolated pilot.
- **Good:** `scripts/wsl_storage.py` enforces hot-root ext4 discipline (refusing DrvFs/9p and tmpfs for worktrees and Git dirs) ahead of WSL/Orca writes.
- **Good:** Built-in fail-safe degradation (CLI `v1.4.4+`): unavailable local sandboxes automatically hide `auto` mode and fall back from `proceed-in-sandbox` to `request-review`.
- **Bad:** Local loopback RPCs (such as `ConversationService` on `http://$ANTIGRAVITY_LS_ADDRESS`) are blocked inside the local sandbox (`"Port ... not allowed for HTTP"` / HTTP `403`) and require scoped unsandboxed approval; Windows AppContainer leaves folders outside the user profile readable (though non-writable).
- **Neutral:** Multi-harness workstations running Codex CLI alongside AGY retain Codex CLI's own OS-native sandbox (Linux `bubblewrap`/seccomp + macOS Seatbelt) strictly within Codex sessions—never conflated with AGY's native Linux kernel namespaces.

### Confirmation

Execute the following automated fitness checks from the repository root:

```bash
# 1. Verify AGY CLI supports OS-native sandbox execution mode
agy --help 2>&1 | grep -Fq -- '--sandbox'

# 2. Verify repository baseline permissions enable terminal sandbox with zero tilde deny rules
python3 -m unittest tests/test_hooks_and_handoff.py -v

# 3. Verify zero custom Dockerfile/chroot/privileged wrappers exist in tracked .agents/ sources (paths-only, fail-closed under set -e: only exit 1 = no matches passes; excludes untracked/secret configs)
test -d .agents || exit 1; [ -n "$(git ls-files -- .agents/)" ] || exit 1; rc=0; git grep -l -E "(chroot|docker run.*--privileged|--dangerously-skip-permissions)" -- .agents/ || rc=$?; [ "$rc" -eq 1 ] || exit 1

# 4. Verify manifest seal & L0 disjointness gate pass cleanly
python3 scripts/verify_manifest.py --verify
```

## Pros and Cons of the Options

### Option 1: Split Upstream Isolation (AGY OS-Native Local + MicroVM/gVisor Cloud)
- **Pros:** Zero local daemon overhead; native integration with AGY `permissions.md` (`read_file`/`write_file` mounts + `read_url` -> `AllowedDomains`); hardware KVM (`Firecracker`) or user-space kernel (`gVisor`) containment for untrusted cloud execution; passes the 5-Question Zero-Self-Invention test (100% upstream runtimes, zero custom kernel/container glue, clean install without forks).
- **Cons:** Selecting an adopt-on-trigger cloud microVM backend requires matching workload shape when isolated `Inspect AI` / OCI cloud trials begin (standalone `Harbor` retired `2026-12-08`).

### Option 2: Plain Docker Containers Everywhere
- **Pros:** Familiar developer tooling and portable OCI images.
- **Cons:** **Rejected** — shares the host Linux kernel (insufficient against adversarial or hallucinated kernel-escape exploits in multi-tenant cloud/eval runs); adds daemon startup latency, volume-mount permission friction on macOS, and breaks access to local host toolchains during interactive editing.

### Option 3: Custom Shell Jail / Unrestricted Host Execution
- **Pros:** Zero external dependencies.
- **Cons:** **Rejected (Fails Zero-Self-Invention Gate)** — custom shell parsers/regex jails are trivially bypassed by command smuggling (`$(...)`, symlinks, `fd -X`), while unrestricted `Turbo` / `--dangerously-skip-permissions` exposes host credentials and breaks defense-in-depth on untrusted repositories.

## Clean Upstream Installation & Adapter Boundary

| Scope | Canonical Upstream | Registry / Channel | Exact Verified Version (`2026-12-05` unless noted) | Clean Pinned Install Command | Post-Install Smoke / Verify Command |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Local OS-Native** | Antigravity Terminal Sandbox | Bundled in AGY App / `agy` CLI | App `2.40.1` / CLI `1.5.22` *(retained baseline; upstream-stable per machine per `ADR-0004`/`ADR-0006`)* | Bundled (zero extra install; enable via `agy --sandbox`, `enableTerminalSandbox: true`, or `agentMode: "auto"`) | `agy_version=$(agy --version) && python3 -c 'import re,sys; m=re.fullmatch(r"(\d+)\.(\d+)\.(\d+)",sys.argv[1]); sys.exit(0 if m and tuple(map(int,m.groups()))>=tuple(map(int,sys.argv[2].split("."))) else 1)' "$agy_version" 1.5.22 && agy --help 2>&1 \| grep -Fq -- '--sandbox'` |

*Historical cloud SDK inventory (pruned from active registry `2026-12-05`, zero live consumers):* `e2b`, `e2b-code-interpreter`, `@e2b/code-interpreter`, `daytona`, `@daytona/sdk`, `modal`, and `@cloudflare/sandbox` + `wrangler` remain excluded. Standalone `Harbor` retired `2026-12-08` under `ADR-0011`.

**Thin-Adapter Boundary:** Repository code supplies only declarative sandbox configuration—an **operator template** (`.agents/templates/permissions.baseline.json`, whose `/Users/<your-user>/...` placeholders MUST be substituted with resolved absolute host paths before deploying into AGY's OS sandbox and validating live mount/egress isolation on disposable paths) plus the read-only `scripts/wsl_storage.py` mount-table preflight. Never vendor container runtimes, mutate host Docker daemons, or re-implement syscall filtering.

## More Information

- Antigravity Terminal Sandbox: `https://antigravity.google/docs/sandbox.md`
- Antigravity Permissions (Sandbox integration & `AllowedDomains`): `https://antigravity.google/docs/permissions.md`
- E2B Sandboxes: `https://e2b.dev/resources/best-code-execution-sandboxes-for-ai-agents`
- Daytona Cloud Computers (historical reference, repository archived 2026-10-03): `https://www.daytona.io/`
- Modal Sandboxes: `https://modal.com/blog/top-code-agent-sandbox-products`
- Cloudflare Containers & Sandbox SDK 1.0: `https://blog.cloudflare.com/faster-agent-sandboxes`
- Repository Architecture & Registry: [Convergence Stack](../convergence-stack.md), [Clean Upstream Installation Registry](../clean-install-registry.md), [Manifest Guide](../manifest-guide.md)
