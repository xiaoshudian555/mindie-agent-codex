---
name: motor-deploy
description: "Deploy a named Motor service with its native deployer in a concrete target environment, or check that deployment's preflight and status. Use for Motor 部署、起服务、部署前检查. Generic Docker/RBG startup and code-only tasks keep their own workflow."
---

# Motor deploy

Use Motor's native deployer through the existing MindIE Agent remote-dev MCP.
Read [target and transport](references/target-and-transport.md) first.
This skill does not require a local motor-workspace checkout.

## Resolve the requested action

- Discussion or a deployment example: explain or inspect; do not execute a live action.
- Preflight/status: inspect the selected endpoint and cluster only.
- Deploy: require a named service/model, concrete target, existing native
  configuration, and authorization covering that target. An explicit deployment
  instruction supplies authorization; do not ask again within its scope.
- Restart, stop, scale, source replacement, wheel building and fault injection
  are outside this initial integration. Report that boundary rather than infer
  permission from deploy or diagnose.

Missing target facts block only dependent steps. Never select a host from the
current directory or an old successful run.

## Procedure

1. Read current remote `user_config.json` and `env.json`, selected Motor version
   and `<motor_source>/examples/deployer/deploy.py --help`. Confirm namespace
   (`motor_deploy_config.job_id`), model/served name, deploy mode, image,
   weight mounts, P/D placement, parallel sizes, NPU requirements and ports.
   Do not invent fields or silently edit config; report a missing or
   inconsistent value. Config authoring is outside this initial integration.
2. Read [native preflight and deploy](references/native-deploy.md), including
   the mode-specific [environment contract](references/environment-contract.yaml).
   Query live API resources, scheduler/operator health, nodes, services and
   access from the selected remote host using the explicit kube context.
3. For preflight-only requests, report results and stop before dry-run. A native
   dry-run writes generated files on the remote filesystem even though it does
   not apply cluster resources; run it only within a deploy/config-validation
   request that covers those output files.
4. Run native dry-run, review generated manifests and server-side validation as
   described in the reference. Show the exact target, namespace, config path,
   command and generated changes. Stop on a failed prerequisite.
5. Run native `deploy.py --config_dir <config_dir>` only within the user's
   authorized scope. Track its returned session; reconcile uncertain effects
   before retrying. A command timeout is not proof that no resources exist.
6. Inspect current generated workloads and service endpoints. Then load
   [Motor validation](../motor-validate/SKILL.md) for Coordinator readiness and the requested basic inference.
   Report deployment, readiness and inference as separate observations.
7. On dry-run/deploy failure, missing expected workload/endpoint, or bounded
   startup timeout, load [Motor diagnosis](../motor-diagnose/SKILL.md) before retry or repair. Diagnosis
   itself does not authorize mutation.

## Report

Include endpoint/context/namespace, source revision, config and output paths,
exact commands, session handles, exit status, observed resources, validation
results and evidence references. Distinguish `PASS`, `FAIL`, `BLOCKED`, `NOT RUN`
and unresolved external effects. A successful deploy command alone is not
proof of readiness or inference.

## Private Motor knowledge

For relevant prior experience, use [Motor private knowledge](../motor-knowledge/SKILL.md)
with `domain: motor`. Verify retrieved conditions against current evidence.
After a verified reusable milestone, follow its selected-evidence write workflow
and report local vs private-PR status separately. Knowledge failure does not
prevent live evidence collection. Do not bulk-import transcripts or publish
upstream as a side effect of this workflow.
