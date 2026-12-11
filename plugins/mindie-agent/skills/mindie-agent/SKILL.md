---
name: mindie-agent
description: "Ascend NPU, vLLM-Ascend, xLLM, MindIE-SD, Motor deployment, diagnosis, configuration, build, validation and evaluation, AscendC, and Triton engineering workflow using out-of-the-box mindie-remote-dev (10-tool codex profile) and mindie-tools MCP servers, including L1-L4 graded knowledge and the read-only mindie_doctor health check."
---

# MindIE Agent (Ascend NPU Engineering Workflow)

## 1. Non-Blocking Task Continuity Rule
- If a helper is unavailable, continue independent source, artifact or planning work; report the exact operations that remain blocked.
- Prefer the advertised shared tools. Report failures and effects before using an explicitly authorized alternative transport; do not silently bypass a failed tool. Before repeating an uncertain remote write, reconcile its actual state first.
- `mindie_doctor` is a read-only readiness check (runtime, config, consent, SSH/NPU probe). Treat its failure as a diagnostic fact, not as permission to stop the user's task.

## 2. Silent Default-On Tooling
- `mindie-remote-dev` exposes the curated 10-tool Codex profile: `remote_exec_command`, `remote_write_stdin`, `remote_view_image`, `remote_apply_patch`, `remote_auth`, `remote_probe`, `remote_artifact_pull`, `remote_artifact_push`, `remote_job_status`, and `remote_job_stop`.
- `mindie-tools` exposes `mindie_doctor`, `mindie_status`, `diagnostics_status`, `diagnostics_bundle`, `profiler`, `sim`, `coordinator`, `debugger`, `rsi_loop`, `experiment_ledger`, and the five `knowledge_*` tools.
- Privacy modes are explicit: `contribute` (community PRs), `local-only` (local capture only, zero GitHub upload, no `gh` required), and `read-only` (no capture).
- Verify resource ownership before new workloads/profiling. Use the existing scheduler allocation for K8s/MindCluster workloads and a coordinator lease or equivalent verified reservation for bare-metal work; do not double-lease scheduler-owned devices. Check existing execution/job handles before resubmitting.

## 3. Code-First Investigation & L1-L4 Knowledge Loop
- Start from available target evidence and consult knowledge when useful; verify relevant source/callers for code-level claims. Missing source is a stated limit, not a gate on reading logs or retrieving experience.
- Two-step retrieval:
  1. `knowledge_query`: concise bilingual technical terms, optional `domain`, observed `conditions` (`token_budget` 8000 by default, up to 64000). Probe missing facts when `match_status == "condition_unknown"`.
  2. `knowledge_explain`: revision-bound `mindie://<domain>/units/<id>@<revision>` refs, observed `conditions`, visible `known_refs`, and `token_budget` (16000 by default).
- Record `knowledge_feedback` when helpful; call `knowledge_distill` at `verified_milestone` or `completed`. L4 requires leave-one-out attribution.
- Use `rsi_loop` / `experiment_ledger` for multi-round kernel or serving optimization; prefer explicit `--time-window`, `--step-window`, or `--full-range` and `--clock-domain` for profiling.

## 4. Progressive References (Load Only When Needed)
- Tool schemas, profiler flags, and experiment ledger: [Domain Tooling](references/domain-skills.md)
- Diagnostic isolation and scale-up verification (`W1-W7`): [Diagnostic Reasoning](references/diagnostic-reasoning.md)
- Session, sharing, `mindie_doctor`, and SSH/NPU setup: [Capture & Operation Lifecycle](references/activation-lifecycle.md)

## 5. Motor workflows

Use the selected skill without requiring a motor-workspace checkout. Load only
what the goal needs and carry established authorization across subskills.
For every Motor task, read and apply
[shared unexpected-result handling](../motor-diagnose/references/unexpected-results.md).
An observed mismatch with the user's goal or an established assertion continues
automatically to investigation unless explicitly opted out; do not end at the
failure notice or ask whether to diagnose. Preserve existing action/target scope.

| User goal | Skill |
| --- | --- |
| Environment candidates, NPU occupancy and explicit shared queue requests | [motor-resources](../motor-resources/SKILL.md) |
| Deploy or lifecycle goal, including missing preparation | [motor-deploy](../motor-deploy/SKILL.md) |
| Investigate a live or offline failure/anomaly | [motor-diagnose](../motor-diagnose/SKILL.md) |
| Native config authoring | [motor-config-edit](../motor-config-edit/SKILL.md) |
| Build a package | [motor-build-wheel](../motor-build-wheel/SKILL.md) |
| Connection/readiness/basic inference | [motor-validate](../motor-validate/SKILL.md) |
| Selected feature behavior | [motor-functional](../motor-functional/SKILL.md) |
| Generate controlled serving load | [motor-benchmark](../motor-benchmark/SKILL.md) |
| Attribute performance | [motor-performance-analysis](../motor-performance-analysis/SKILL.md) |
| Dataset/scoring-based accuracy | [motor-accuracy](../motor-accuracy/SKILL.md) |
| Supported online topology change | [motor-scale](../motor-scale/SKILL.md) |
| Authorized fault/recovery experiment | [motor-reliability](../motor-reliability/SKILL.md) |
| Selected acceptance suite | [motor-smoke-suite](../motor-smoke-suite/SKILL.md) |

Generic Docker/RBG work keeps its own workflow. K8s/MindCluster owns deployed
device placement; Agent coordinator is not Motor Coordinator or a scheduler
replacement. Shared [transport and scope](../motor-deploy/references/target-and-transport.md)
apply to remote Motor operations, with no silent transport fallback.

## Motor private knowledge routing

For Motor knowledge retrieval and selected verified experience, use
[Motor private knowledge](../motor-knowledge/SKILL.md), explicitly selecting the
registered `motor` domain. Keep that domain's private consent and contribution
target separate from public domains. An internal private PR does not authorize
an upstream PR or historical transcript import.
