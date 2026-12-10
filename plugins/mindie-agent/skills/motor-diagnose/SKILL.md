---
name: motor-diagnose
description: "Read-only diagnosis of Motor deployment, startup, Coordinator readiness and inference failures. Use for Motor 定位、排障、启动失败、推理失败, or after a failed native deployment or basic validation."
---

# Motor diagnose

Read [target and transport](../motor-deploy/references/target-and-transport.md).
Use the shared remote-dev tools and selected kube context. No local workspace,
private experience script, prior run ID, or successful deployment is required.

## Preserve and collect

Record the symptom, failed stage, endpoint/context/namespace, UTC time window,
exact command/exit status, expected and actual result. Preserve first-failure
output before any retry. If an external write's result is unknown, inspect
actual resources and the original session rather than rerun the write.

Collect what can exist at that stage, bounded to relevant resources:

```bash
kubectl --context "$CTX" get all -n "$NS" -o wide
kubectl --context "$CTX" get events -n "$NS" --sort-by=.lastTimestamp
kubectl --context "$CTX" describe pod -n "$NS" "$POD"
kubectl --context "$CTX" logs -n "$NS" "$POD" --all-containers --timestamps
kubectl --context "$CTX" logs -n "$NS" "$POD" --all-containers --previous --timestamps
```

Missing previous logs or an absent namespace is an observation, not a reason to
invent evidence or stop all other relevant collection. Follow existing workload
ownership to choose Pods; include involved CRs, services/endpoints, current native
config, generated manifests and existing deployer auto-log output when relevant.
Read [diagnostic routing](references/routing.md) to discriminate causes.

## Boundaries and report

Diagnosis authorizes no config edits, retries, restart, delete, repair, scaling,
source synchronization or fault injection. Redact secrets from reported config
and logs. Save artifacts only under an explicitly chosen local evidence path,
not tracked plugin/source files. Existing selected knowledge may help, but
knowledge access or experience capture is not required to collect live facts.

Report primary category and confidence, symptom vs proximate/root cause,
chronological evidence with source commands, ruled-out alternatives, missing
facts, and the smallest next check. Use `unknown` if evidence cannot distinguish
hypotheses. Suggest a mutation only as a separate action needing authorization;
do not mistake a missing package/runtime for permission to install or repair it.

## Private Motor knowledge

For relevant prior experience, use [Motor private knowledge](../motor-knowledge/SKILL.md)
with `domain: motor`. Verify retrieved conditions against current evidence.
After a verified reusable milestone, follow its selected-evidence write workflow
and report local vs private-PR status separately. Knowledge failure does not
prevent live evidence collection. Do not bulk-import transcripts or publish
upstream as a side effect of this workflow.
