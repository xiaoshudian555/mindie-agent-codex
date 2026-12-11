# Motor skills local integration

This fork provides 14 Motor skills over the existing MindIE Agent runtime.
Deployment and diagnosis follow the requested outcome and current evidence;
examples and historical profiles do not define an exhaustive capability list.
See [the Chinese design and usage guide](motor-skills-design.zh-CN.md) for the
reasoning, skill responsibilities, migration and verification limits.

## Install or refresh

Use the canonical local marketplace, with its source pointing to this fork:

```bash
codex plugin marketplace add /path/to/fork --json
codex plugin add mindie-agent@mindie-agent --json
codex plugin list --json
```

Inspect any existing marketplace source before replacing it. This is a local
development build retaining upstream seed 0.1.40, not an official release.
Reload the host/open a new chat to discover refreshed skills and MCP tools.
Verify installed files: editing the source alone need not refresh a cached plugin.

## Entry points

Use the mindie-agent: namespace to avoid old workspace skill name collisions.
No local motor-workspace checkout is required.

| Goal | Invocation |
| --- | --- |
| Deploy / update / restart / stop / preflight | `$mindie-agent:motor-deploy` |
| Live or offline failure investigation | `$mindie-agent:motor-diagnose` |
| Host/NPU inventory and candidate selection | `$mindie-agent:motor-resources` |
| Native configuration | `$mindie-agent:motor-config-edit` |
| Package build | `$mindie-agent:motor-build-wheel` |
| Connectivity, readiness, basic inference | `$mindie-agent:motor-validate` |
| Feature assertions | `$mindie-agent:motor-functional` |
| Controlled serving load | `$mindie-agent:motor-benchmark` |
| Performance attribution / profiling decision | `$mindie-agent:motor-performance-analysis` |
| Dataset/scoring-based evaluation | `$mindie-agent:motor-accuracy` |
| Supported online topology change | `$mindie-agent:motor-scale` |
| Fault, recovery and restoration experiment | `$mindie-agent:motor-reliability` |
| Selected acceptance cases | `$mindie-agent:motor-smoke-suite` |
| Private knowledge retrieval/distillation | `$mindie-agent:motor-knowledge` |

Deploy discovers missing preparation rather than rejecting absent config.
Diagnose selects discriminating checks rather than running a fixed log checklist.
Capabilities and dependencies come from the selected Motor revision, actual
native interfaces and effective environment. Familiar ports and component names
are hints to verify. Basic checks remain separate from functional, performance,
accuracy and reliability claims.

## Automatic recipes and feature composition

motor-config-edit now discovers native Motor recipes first and falls back only
to vLLM-Ascend model recipes. It converts supported literal arguments, records
source hashes/revisions and composes independent feature mappings (MMC and
prefix caching). Existing user configs can use compose without another search.
No-match stops and notifies the user; no third-party recipe provider is consulted.
See [recipe design and verification](motor-recipes.zh-CN.md) for the actual
supported forms, staged MMC setup, real repository cases and remaining checks.

## Unexpected results: continue diagnosis by default

Every Motor skill directly loads the same unexpected-result policy. A mismatch
with the user's goal or an established assertion continues to investigation
unless the user explicitly opts out. Successful exit status is insufficient
when the actual goal is unmet. Existing authorization, privacy, restoration and
cleanup scope remain in force; investigation does not authorize extra mutations.
See [shared policy design and verification](motor-unexpected-results.zh-CN.md)
for expected negative tests, performance routing, stopping conditions and limits.

## Shared components and scope

Remote work uses existing remote-dev commands, sessions and artifacts. The
native deployer/build/update path remains authoritative; there is no new backend,
MCP server, host hook, dependency or configuration format. Build is separate from
installation and restart. Scheduler allocation and resource reservations remain
separate from observations of idle cards.

Keep authorization across subskills, tied to target and action. Read-only work
never implies repair or load. Report failed helpers, continue independent work,
and use another transport only when explicitly authorized. Reconcile uncertain
writes before retrying. Preserve user files and clean up only task-owned resources.

Private domain configuration/consent and the existing knowledge bridge are
retained. Selected verified evidence can use existing validation/redaction/outbox;
local application, private PR and merged feed are distinct receipts. There is no
implicit upstream publication, transcript bulk import or global public consent.

## Verification

All 14 skills passed structural checks and native discovery outside the repo;
39 installed Motor files matched source. Isolated repository tests: 28 passed,
2 skipped. The refreshed installed remote MCP advertised all 10 tools and ran
real authorized read-only identity/context-bound Kubernetes checks. The installed
knowledge bridge retrieved an existing private Motor unit. Frozen hook bytes
and shared runtime code were unchanged.

These are installation/component/connectivity checks. No full new-chat model
workflow or live deployment, readiness, inference, package build, benchmark,
accuracy, scaling or fault experiment was run in this revision. Scenario review
is not behavioral acceptance. The PATH CLI used is 0.144.5, outside the upstream
manifest range (0.153.4 or >=0.162.0-alpha.2); full hook/host compatibility requires
a supported host. No host upgrade or hook trust modification was performed.

Private targets, credentials and raw evidence are not bundled in this public
fork. See the design guide for remaining real-world acceptance scenarios.

## Shared cluster environment queue prototype

An explicitly requested shared environment booking can use motor-resources's
owner-bound client. The independent host application is documented in
[resource-portal](../services/resource-portal/README.md). It uses one authenticated
FIFO and a native Kubernetes Lease for environment-use registration; it does not
assign physical cards or replace K8s scheduling. Both browser and Agent must bind
a reachable human owner. Installation/registration is separate from ordinary
read-only resource inventory, which never implies booking or deployment.

Agent 首次接入和永久／临时白名单见 [一次确认接入说明](resource-portal-onboarding.md)。新版客户端内置冒烟门户的公开证书，网页确认后自动保存并续期凭证，无需用户手动配置 token 或 CA。
