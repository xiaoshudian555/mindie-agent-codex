# Motor skills local integration

This fork adds four Motor workflows to the existing MindIE Agent plugin.
It reuses the existing `mindie-remote-dev` Codex profile; it adds no MCP server,
controller, dependency, lifecycle hook, automatic knowledge domain or evaluator.

## Install and refresh locally

From a clone of this fork (replace `/path/to/fork` with its absolute path):

```bash
codex plugin marketplace add /path/to/fork --json
codex plugin add mindie-agent@mindie-agent --json
codex plugin list --json
```

Open a new chat/reload the desktop app after installation so the host discovers
the new skills and MCP tools. The current chat may retain its old tool catalog.
Check that the installed plugin is enabled and its source points to this clone.
After editing skills, refresh the local marketplace/install and verify the
installed files; editing a fork is not sufficient to change an existing cached
plugin. The host adapter expects the canonical mindie-agent marketplace identity.
Keep its configured source local and pointing to this fork; do not switch it
to the official Git source during local development. If an official marketplace
is already configured, inspect it before replacing that source.
This is an unpublished local development build retaining upstream runtime seed
0.1.40; it is not a new official plugin release.

## Use

Codex advertises plugin skills with the `mindie-agent:` namespace. Use that
qualified name to avoid selecting a same-named user/global Motor skill.

- `$mindie-agent:motor-resources`: read-only host/NPU occupancy and K8s allocation inventory.
- `$mindie-agent:motor-deploy`: preflight/status or an explicitly authorized native deployment.
- `$mindie-agent:motor-diagnose`: read-only evidence collection and causal diagnosis.
- `$mindie-agent:motor-validate`: connection-only, readiness-only, or basic inference checks.

For example, request a connection-only check by giving a host/port/user and the
selected kube context. For deployment additionally give a named service/model,
remote Motor source path, native config directory and target namespace. The
skill reads current user_config.json/env.json and uses the target version's
native deployer. It does not require a local motor-workspace or source syncing.
Explicit task authorization persists within its stated target and actions;
read-only checks never grant permission to deploy, restart or repair.

Remote execution uses `remote_exec_command` (`cmd`, `workdir`, endpoint fields),
continues returned `session_id` with `remote_write_stdin`, and uses existing
job/artifact controls. Skills resolve actual advertised tool schemas and never
pass local approval/escalation fields to remote-dev. Missing tools or uncertain
writes are reported; Motor operations do not silently fall back to raw SSH.

Readiness requires Coordinator management `/readiness` on port 1026 with
`ready=true`; basic inference uses the separate inference Service on port 1025.
Neither a Pod Ready flag nor an HTTP models listing proves inference. Temporary
port-forwards are owned, tracked and stopped. Accuracy, performance, RAS, scale,
stop/restart, parity, wheel replacement and full smoke-suite are outside this
initial integration. No Motor knowledge corpus is registered by copying skills.

## Maintenance and provenance

Adapted from motor-workspace's motor-deploy, motor-deploy-preflight,
motor-deploy-configure, motor-k8s-deploy, motor-startup-diagnosis, motor-diagnosis,
motor-smoke and motor-functional contracts. The preflight environment-contract
is retained as reference data and must be checked against the selected Motor
version. Personal inventory, authentication, private logs and experience scripts
are deliberately not bundled.

Start debugging at `skills/mindie-agent/SKILL.md` for routing, then the selected
Motor SKILL.md. Shared transport semantics live in motor-deploy's references;
preflight/deploy and diagnosis routing have separate on-demand references.
Do not modify frozen hooks or shared runtime packages for a skill-only change.

Validate new skills with skill-creator quick_validate.py; run the repository LF
check and git diff --check. Test the installed plugin's actual MCP entry, tools
catalog and authorized real remote connection. Plugin discovery alone is not an
end-to-end deployment test. Keep hostnames, credentials and raw live output out
of public commits; archive sanitized verification outcomes in review notes.

## Verification of this integration

- Three new skills pass skill-creator structural validation.
- Native Codex skills/list discovers all three namespaced Motor skills from
  the installed plugin in a non-workspace directory.
- Existing non-NPU repository tests: 24 passed, 2 skipped (native opt-in tests).
- Installed plugin MCP initializes and advertises all 10 Codex remote tools.
- Through that installed MCP, existing workspace credentials were imported with
  install_key=false; host identity and an explicit-context kubectl node query
  completed with exit code 0 on the user-selected real host.
- No deployment, readiness, inference, performance or RAS run was performed;
  these remain unvalidated. Read-only command execution still creates the
  shared transport's ordinary job records/logs.
- The desktop chat's refreshed skill catalog requires a host reload/new chat.

The actual private host, credential path and raw logs are retained only in local
verification records, not in this public fork.

The PATH CLI used for model-free checks is codex-cli 0.144.5, which is outside
the upstream manifest's declared host range (0.153.4 or >=0.162.0-alpha.2).
Skill discovery, installation and direct installed-MCP checks above succeeded;
that does not establish full host-hook compatibility or a new-chat model turn.
Use a host within the declared compatibility range for full plugin acceptance.
No host upgrade or automatic hook trust change was performed here.

## Resource inventory

Ask `$mindie-agent:motor-resources` to inspect explicit hosts or an existing
private inventory. It queries npu-smi and selected-context Kubernetes nodes/Pods
through shared remote-dev and reports candidate idle, occupied, unknown and not
checked separately. It does not scan network ranges, acquire leases, clean up
workloads, or deploy. Empty process tables and low utilization alone are not a
resource reservation. Per-card runtime observations and K8s numeric headroom
are separate assertions. No private inventory or credentials are bundled.

A real user-selected host was queried via the installed MCP for npu-smi and
node/Pod JSON. Other inaccessible endpoints remain unknown; the scan stopped
rather than call inaccessible machines idle. Raw host/card results stay in
local verification artifacts. This does not validate deployment or inference.


## Private Motor knowledge

`$mindie-agent:motor-knowledge` retrieves the separately registered `motor`
domain and distills selected verified evidence to the user's private repository.
The repository and scoped consent are user configuration, not plugin assets.
The existing knowledge engine owns redaction, validation, outbox and publication.
The Motor bridge under `skills/motor-knowledge/scripts/knowledge.py` supplies
the actual cwd and host-exported chat identity to the shared dispatcher when
the MCP path lacks the cwd needed for scoped writes. It requires foreground
proposals, verifies the live private target before writes, enforces project
scope and preserves uncertain outcomes without replay. No additional Agent runs.

A real selected-evidence proposal was published by the existing outbox to an
internal private PR, reviewed and merged for acceptance, synchronized through
the installed knowledge MCP and retrieved. A fresh reader with no local
candidates independently fetched the same private Git source and matched the
unit. Repository tests after this change: 28 passed, 2 skipped. These results
validate the tested private knowledge flow, not a complete new-chat model turn
or all native hooks on the older host CLI described above.

Future contributions open internal PRs in the configured private repository;
no upstream PR is implied. Raw Stop transcript capture remains disabled, global
public-domain contribution consent is unchanged, and historical transcript
import is a separate explicit task. Existing records can be candidate sources,
but platform adapters, compression handling, deduplication and evidence checks
are needed before any large import.
