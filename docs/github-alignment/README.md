# GitHub alignment with upstream OpenClaw

Samuel's goal (27 October 2026, platform#250): our GitHub org works in step
with the public upstream openclaw org, as close as is practical. That covers
bots, Actions, labels, issue and decision flows, and support run by OpenClaw
tools. The master build order (platform#215) still decides when a live change
happens. Plan page: [GitHub alignment](https://claude.ai/artifact/P47pdZwiomiXXqDugJoCsZ).

Upstream moves fast, so the target moves too. This folder is the living record.

| File | What it holds |
| --- | --- |
| [register.toml](register.toml) | One row per area: upstream, ours, status, score today and after the plan, phase, the reason a gap stays, the date we decided, and the re-check trigger. |
| [snapshot.json](snapshot.json) | The names upstream published when we last matched: workflows, path label rules, issue forms, PR sections, root AGENTS.md sections, code owner teams, bot app keys, bot names and ClawSweeper labels, with the upstream commits. |

## Ownership decision — 7 November 2026

Samuel approved adoption at 18:06 Adelaide, including Peter’s personal setup
for his personal IAMSamuelRodda repository. Ownership boundaries:

- **Organization safety:** `tofu/github/organization.tf` owns default-branch
  deletion and force-push protection only, with explicit writer exclusions.
  Source is ready; the 7 November organization API read reports an Enterprise
  plan, which supports organization rulesets. Activation still awaits a gateway
  organization credential route and complete existing-rules inventory. No
  permissions change here. See [the stack
  runbook](../../tofu/github/README.md).
- **Product correctness:** each repository owns CI, required contexts, release
  inputs and product safeguards. Independent review stays. There is no new
  blanket PR/check/approval policy and no silent removal of product rules.
- **Reusable releases:** [openclaw/release-workflows](https://github.com/openclaw/release-workflows)
  is canonical. Consumers use its documented archetype and `@v1` compatibility
  contract, not a divergent copied engine. Product callers own their inputs,
  qualification, credentials and publication gates. Adoption does not authorize
  release dispatch, signing, publication or a new token grant.
- **Common skills:** [openclaw/agent-skills](https://github.com/openclaw/agent-skills)
  is canonical. Its installer supplies selected common skills, not independently
  maintained hand-copied long upstream skills in the tools payload. Product
  skills stay with their products. Arc Forge-only instructions, routing and
  deployment adapters remain in `arcforgelabs/tools`; that owner handles source
  selection and installation. Platform adds no competing instruction sync.
- **Personal setup:** Peter’s pointer-based personal instruction pattern belongs
  in `IAMSamuelRodda/tools` for Samuel’s personal setup only. It is not an
  organization instruction owner or a rollout over company/fork instructions.
  The tools owner performs that adoption separately.

The [release owner assessment](release-owners.md) records current publishers and the contracts that prevent direct caller replacement.

### Verified upstream target

Read on 7 November through
`GET /repos/openclaw/openclaw/rulesets/15754217`: organization-owned
`protect main` is active, includes `~DEFAULT_BRANCH`, excludes
`refs/heads/clawsweeper-state`, and contains **only** `deletion` and
`non_fast_forward`. The repo endpoint exposes the inherited org rule. The org
endpoint returned 404 without `admin:org` scope; that does not prove missing
entitlement. We requested no new scopes. Do not infer blanket upstream
code-owner/PR/check requirements from this minimal rule. Arc Forge exclusions
differ deliberately; the stack runbook records the writer contracts.

Canonical source heads read: release-workflows
`a3c83188f344414c993f6a5e4b43f16317ffc6f0` and agent-skills
`02f3158379a7ec355d73c92bf97d432fafb2adc9`. Both were read directly, not
inferred from [Peter’s personal agent-scripts](https://github.com/steipete/agent-scripts),
whose README separately describes personal rules and links to public shared
skills. The release README requires protected frozen source, immutable
same-run artifacts, independent credential-free verifiers and exact-byte
publication gates. The skills README names itself the canonical common source
and keeps product-specific skills with products. This decision is not proof
of completed caller migration or active host installation.

## Maintainer project owners

The [49-choice map](maintainer-adoption.json) records each adopted item’s source and exact Platform destination.
Root [AGENTS.md](../../AGENTS.md) owns project principles.
The [Platform maintainer](../../.agents/skills/platform-pr-maintainer/SKILL.md) and
[repair sweep](../../.agents/skills/platform-repair-sweep/SKILL.md) own project procedures.
They reference unchanged upstream documents and list only necessary Platform substitutions.
These project skills are not general harness installations.
Read exact choices from the map’s immutable Tools revision.
Source routing does not prove live writer capability or deployment acceptance.
This migration adds no test, validator or CI implementation.

[PR #954](https://github.com/arcforgelabs/platform/pull/954) owns Platform Testing and its proof standard.
The project maintainer and repair sweep use that owner, not a separate proof-routing skill.
Consumer integration remains open until the new source lands.
For temporary inspection, read the [reviewed testing source](https://github.com/arcforgelabs/platform/blob/ca521a7fb86a1aed6b26888470bdea9d53e961c8/.agents/skills/platform-testing/SKILL.md)
and [reviewed proof standard](https://github.com/arcforgelabs/platform/blob/ca521a7fb86a1aed6b26888470bdea9d53e961c8/docs/proof-standard.md#platform-testing).
The P34 links name exact reviewed source in [PR #951](https://github.com/arcforgelabs/platform/pull/951).
[PR #953](https://github.com/arcforgelabs/platform/pull/953) retains the complete P38 disposition; this draft links its exact source.
These dependencies are not bundled here. Their owners retain landing and activation.
The pending local targets are:
- PR #954: `.agents/skills/platform-testing/SKILL.md` and `docs/proof-standard.md#platform-testing`.
- PR #951: `docs/operations/maintainer-deployment-handoff.md`.
- PR #953: the complete disposition below `references/triage.md#p38`, including `#activation-boundary`.
Current P38 is a temporary source pointer. P36/P37 retain the reserved prefix.
After dependencies merge, refresh once against main and retain their complete source.
Resolve local targets before final delivery. Draft discovery does not prove activation or complete consumer cutover.
The Tools generator also needs its owner cutover to prevent obsolete pointers from returning.

## Platform preparation and landing

[Platform landing qualification](platform-landing.md) records P18–P22 and P43.
It names the installed protected route, exact-head gates, unsupported branches
and the activation boundary. It does not copy the OpenClaw engine.

## How it stays current

1. Each Monday `.github/workflows/upstream-watch.yml` clones the public
   upstream `.github` folder (no key) and compares it with `snapshot.json`.
2. For each set that changed it opens or updates one `Upstream drift: ...`
   issue. The issue names the register rows that follow that set.
3. For each row with a `recheck_by` date that has passed it opens a
   `Re-check due: ...` issue.
4. An agent answers the issue with one pull request. It either matches
   upstream, or keeps the gap and writes the reason, date and trigger in the
   register. Then it refreshes the snapshot:
   `scripts/github-alignment/upstream-watch --write-snapshot`.
   A choice that changes money or a goal goes to Samuel on a decision card.

Every pull request that touches this folder runs the unit tests and checks
that each register row has every field.

## Gap reasons

| Reason | Meaning |
| --- | --- |
| `none` | No barrier. We match it in the phase given. |
| `budget` | The upstream part is a paid product or paid compute. |
| `tokens` | The part calls a model for each item, so it costs per use. Model calls go through ClawRouter. |
| `scale` | The part pays off only with more people or more items than we have. |
| `order` | The part waits on a master build order step (platform#215). |

## Related files

- `.github/labels.json` and `.github/labeler.yml`: our labels and path label
  rules, in upstream's shape. Phase 1 applies them with `tofu/github`.
- `.github/workflows/workflow-lint.yml`: actionlint and zizmor, as upstream
  runs them.
- `.github/dependabot.yml`: weekly updates for pinned actions and providers.
