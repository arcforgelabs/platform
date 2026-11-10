---
name: platform-pr-maintainer
description: "Review, triage, repair, or land Arc Forge Platform issues and pull requests."
---

# Arc Forge Platform PR Maintainer

Use only for `arcforgelabs/platform` work. Read root `AGENTS.md`, `VISION.md`, `CONTRIBUTING.md` and current templates.
Read the unchanged [upstream OpenClaw PR maintainer](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/openclaw-pr-maintainer/SKILL.md) before its applicable branch.
Use these mappings for repository names, source links and tools; do not rewrite the upstream workflow.
Resolve upstream relative links at the recorded pin, not against this Platform folder.
Read each applicable dependency in full, including further required references.
Stop only the affected branch if required source is unreadable.
This file is not a general harness skill. Arc-only exceptions retain their original actor and task scope.

## Platform reference map

| Upstream reference | Platform owner |
| --- | --- |
| `openclaw/openclaw` | `arcforgelabs/platform` |
| Root project instructions and templates | Root `AGENTS.md`, `CONTRIBUTING.md` and `.github/` |
| `ghx`, bare GitHub writer | Installed stock `octopool gh`; [transport owner](../../../tofu/octopool/README.md) |
| `scripts/pr`, publication and recovery | [Platform landing](references/landing.md); no native-engine equivalence claim |
| `$openclaw-testing` and repository test commands | [Platform proof](../arcforge-proof/SKILL.md) and [proof standard](../../../docs/proof-standard.md) |
| Review selection | [Review route](../../../docs/reference/pull-request-review-flow.md) |
| Queue, labels, assignment and closure | [Triage](references/triage.md) |
| Author or regression research | [Attribution](references/attribution.md) |
| Team updater, Night Watch | [Platform handoff](https://github.com/arcforgelabs/platform/blob/48e269199cd582f3185ef05578e2ed9d5acc5792/docs/operations/maintainer-deployment-handoff.md), [operations owners](../../../docs/operations/README.md) and [gateway route](../../../docs/gateway-access.md) |
| Release and fix-inclusion claims | [Release owners](../../../docs/github-alignment/release-owners.md); actual ancestry and containing tags |

## Adopted source routes

The [choice map](../../../docs/github-alignment/maintainer-adoption.json) retains the exact accepted choices.
Read each applicable upstream rule; the links below do not replace its full source.

<a id="p04"></a>
- [P04 — Read-only requests](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/openclaw-pr-maintainer/SKILL.md#L21).
<a id="p05"></a>
- [P05 — Repair and ship scope](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/openclaw-pr-maintainer/SKILL.md#L23).
<a id="p09"></a>
- [P09 — Bulk closure](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/openclaw-pr-maintainer/SKILL.md#L15).
<a id="p10"></a>
- [P10 — In-task technical repair](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/openclaw-pr-maintainer/SKILL.md#L14).
<a id="p11"></a>
- [P11 — Invalid or unreachable data](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/openclaw-pr-maintainer/SKILL.md#L14).
  This backed-up repair permission remains Arc-only, within the approved repair. Preserve live data and runtime gates.
<a id="p17"></a>
- [P17 — Direct-main repair](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/openclaw-pr-maintainer/SKILL.md#L13).
  Retain the adopted bounded emergency route without a settings change. Platform currently requires the protected PR fallback.
  A direct-main route needs existing capable protection; urgency grants no bypass or production activation.
<a id="p23"></a>
- [P23 — Public writer/transport](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/openclaw-pr-maintainer/SKILL.md#L64).
  The approved Platform substitution is stock `octopool gh` with its documented authenticated local fallback.
  Verify writer identity. Use actual body files and fresh remote readback.
<a id="p25"></a>
- [P25 — Review-only independent pass](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/openclaw-pr-maintainer/SKILL.md#L60).
<a id="p26"></a>
- [P26 — Review refresh](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/openclaw-pr-maintainer/SKILL.md#L61).
<a id="p28"></a>
- [P28 — Local/remote proof](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/openclaw-pr-maintainer/SKILL.md#L48).
  Use [proof routing](https://github.com/arcforgelabs/platform/blob/dc5dc4db0231703a8d5bd39b17353e61adc9352d/docs/proof-standard.md#proof-routing-p28-and-p30) and [arcforge-proof](../arcforge-proof/SKILL.md).
<a id="p30"></a>
- [P30 — Live proof](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/openclaw-pr-maintainer/SKILL.md#L48).
  Read the same [proof owner](https://github.com/arcforgelabs/platform/blob/dc5dc4db0231703a8d5bd39b17353e61adc9352d/docs/proof-standard.md#proof-routing-p28-and-p30). Do not copy its procedure here.
<a id="p32"></a>
- [P32 — CODEOWNERS](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/openclaw-pr-maintainer/SKILL.md#L54).
<a id="p33"></a>
- [P33 — Advisories](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/openclaw-pr-maintainer/SKILL.md#L16).
<a id="p34"></a>
- [P34 — Team update and notification](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/openclaw-pr-maintainer/SKILL.md#L17).
  Team updater and Night Watch remain upstream-only. Platform uses [existing deployment owners](../../../docs/operations/README.md).
  Read the [P34 handoff](https://github.com/arcforgelabs/platform/blob/48e269199cd582f3185ef05578e2ed9d5acc5792/docs/operations/maintainer-deployment-handoff.md). Source migration grants no live effect.
<a id="p40"></a>
- [P40 — Automatic task-artifact cleanup](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/openclaw-pr-maintainer/SKILL.md#L71).
  This task-owned cleanup permission remains Arc-only. Preserve P41/P42 material and reconcile uncertain effects first.
<a id="p41"></a>
- [P41 — Live cwd](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/openclaw-pr-maintainer/SKILL.md#L70).
<a id="p42"></a>
- [P42 — Protected material](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/openclaw-pr-maintainer/SKILL.md#L74).
<a id="p46"></a>
- [P46 — Release notes](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/openclaw-pr-maintainer/SKILL.md#L63).
