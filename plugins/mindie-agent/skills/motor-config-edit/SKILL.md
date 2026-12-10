---
name: motor-config-edit
description: "Create or revise Motor native deployment configuration from model, topology and feature intent. Use for Motor 配置生成、配置修改、P/D 放置、特性开关; derive fields from the selected version."
---

# Motor native configuration

Read [target and transport](../motor-deploy/references/target-and-transport.md)
for remote work and [Motor knowledge](../motor-knowledge/SKILL.md) when prior
experience or a verified reusable result is relevant. Use current source and
live evidence to check applicability; knowledge failure does not block other work.

Resolve requested model/backend, hardware, topology, placement, package mode and
features from the goal and existing config. Read the selected revision's native
configuration reference, examples/features/config_sample.json, relevant engine
template and config-loading/validation code. Paths are relative to the selected
Motor source, local or remote, not to a required workspace layout.

A known feature mapping is a shortcut, not an allowed-feature list. For an
unlisted feature inspect its actual dataclass/schema, loading path and callers;
record unsupported/unknown capability rather than inventing a field. Check
version-specific aliases/defaults and active role sections. Do not impose a
P/D-only schema on unified, multimodal or a different supported topology.

Start from a suitable native template or the user's existing directory. Write
a complete task-owned user_config.json/env.json copy, preserving the original
unless editing in place was explicitly requested. Set only goal-relevant values;
retain established values and defaults. Infer facts from current evidence before
asking for missing image/model/hardware/namespace choices.

Check types/ranges, model names, role compatibility, TP/DP/EP and device demand,
mounts, ports and placement against the selected implementation. A path written
in JSON is not proof it exists in every Pod. Report source-backed field diffs
and what remains unverified. Config generation does not apply to the cluster.

When deploy/config-validation is requested, hand the directory and unresolved
checks back to [motor-deploy](../motor-deploy/SKILL.md) for native dry-run.
Do not create a second config format or silently update public skill references
with private environment details discovered during ordinary use.
