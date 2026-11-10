---
name: platform-repair-sweep
description: "Run scoped Arc Forge Platform issue and PR repair campaigns with verified outcomes."
---

# Arc Forge Platform Repair Sweep

Use only for an authorized multi-item Platform campaign.
Read the unchanged [upstream repair sweep](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/openclaw-repair-sweep/SKILL.md) and root `AGENTS.md`.
Use [platform-pr-maintainer](../platform-pr-maintainer/SKILL.md) instead of the upstream item maintainer.
Use [Platform Testing](../platform-testing/SKILL.md) instead of OpenClaw-specific test commands.
Use stock `octopool gh` for live GitHub work. Archive discovery is optional when an authorized archive exists.
For upstream review-tool selection, use the [Platform review route](../../../docs/reference/pull-request-review-flow.md) once.
Generic review and behavior-validation skills stay with the OpenClaw harness owner.
Resolve upstream links at the recorded revision. Stop the affected branch if required source is unreadable.
Assign each item or root-cause cluster one owner, checkout, source revision and stopping condition.
Serialize shared Git mutations and preserve stalled workers’ source, proof and recovery evidence.
A campaign does not start from the presence of this skill.

## Adopted source routes

The [choice map](../../../docs/github-alignment/maintainer-adoption.json) retains the exact accepted choices.
Read each applicable upstream rule; the links below do not replace its full source.

<a id="p03"></a>
- [P03 — Autonomous repair and landing](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/openclaw-repair-sweep/SKILL.md#L21).
<a id="p06"></a>
- [P06 — Discovery count](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/openclaw-repair-sweep/SKILL.md#L15).
<a id="p07"></a>
- [P07 — Workers](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/openclaw-repair-sweep/SKILL.md#L18).
<a id="p08"></a>
- [P08 — Closure concurrency](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/openclaw-repair-sweep/SKILL.md#L118).
<a id="p48"></a>
- [P48 — Fixed closure evidence](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/openclaw-repair-sweep/SKILL.md#L108).
<a id="p49"></a>
- [P49 — Shared-main repair scope](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/openclaw-repair-sweep/SKILL.md#L103).
