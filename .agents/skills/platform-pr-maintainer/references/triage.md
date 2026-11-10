# Platform triage, assignment and closure

Read the unchanged [upstream triage reference](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/openclaw-pr-maintainer/references/triage.md).
Use Platform’s actual issue forms, labels, contribution rules and task scope.
Verify a label, its caller and its automation before mutation. Shared bot presence does not prove Platform coverage.
Prove same-or-better current behavior before fixed or duplicate closure.
Preserve unique evidence, active ownership and explicit holds. A keyword does not authorize a closure campaign.

## Adopted triage rules

<a id="p36"></a>
- **P36 — Existing assignment.** Another assignment less than six hours old indicates active ownership. Continue only with direction. Verify relevant assignment time and preserve co-assignees.

<a id="p37"></a>
- **P37 — Closure writer.** Use one authorized closure writer. Do not combine an automation label route with a duplicate manual comment and close. A copied notice is not an automation receipt.

<a id="p38"></a>
- **P38 — Administrative inactivity.** Platform retains no automatic inactivity closure for issues or pull requests. Silence grants no manual closure authority.

### Decision and existing tools — 10 November 2026

Related: [#950](https://github.com/arcforgelabs/platform/issues/950) and [#250](https://github.com/arcforgelabs/platform/issues/250).

Barnacle and ClawSweeper already exist in Arc Forge. Their presence does not establish an inactivity service for Platform.

| Existing owner | Verified role | P38 assessment |
| --- | --- | --- |
| [Shared Barnacle](https://github.com/arcforgelabs/.github/blob/b0fc9bcc89b5219efc0c8e5f855aaedc3ccec6b6/README.md#barnacle) | Reason-label replies, closure rules, PR cap and ping warnings. | Its workflow uses workflow_call. Its runner has no inactivity scan or notice clock. |
| [ClawSweeper source](https://github.com/arcforgelabs/clawsweeper/blob/df0c8fffa0706507452e7cf53f2076f293dbeeeb/config/target-repositories.json) | Hosted review profiles. Arc Forge profiles have empty close rules. | Platform is absent from these profiles and the [hosted target list](https://github.com/arcforgelabs/clawsweeper/blob/df0c8fffa0706507452e7cf53f2076f293dbeeeb/dashboard/wrangler.arcforge.toml). No inactivity executor is selected. |
| [Local ClawSweeper](https://github.com/arcforgelabs/tools/blob/a561e05972b052514b50839f577ee09416d04b59/docs/operations/local-clawsweeper.md) | Existing committed-range review route, including private Platform source. | Review is not closure authority. Keep this route; add no second reviewer service. |
| Platform Actions | Current source and live workflow inventory contain no Barnacle caller or Stale workflow. | Existing Labeler is not proof of a lifecycle writer. |
| [Upstream watch](../../../../.github/workflows/upstream-watch.yml) | Opens or updates drift and re-check issues. | It does not close quiet work. |
| [Deploy recorder](../../../../.github/workflows/plan.yml) | Closes its new Deploy record after successful apply verification. | This is result-based completion, not inactivity cleanup. |

These are source and bounded API observations, not full App installation or deployed Worker acceptance.
No App grant, caller, label, bot rule or runtime setting changes here.
Existing reason-based Barnacle behavior remains outside this decision.

The workload snapshot contains 222 open items: 184 issues and 38 pull requests.
It includes 38 Deploy records, 27 build steps and 30 assigned items.
Blocked and human-gated work remains open by design.
No item has a raw updated_at older than 30 days; this is not a human-activity measurement.
Item count and age alone do not establish a closure need.
Assessment: existing owner-led triage is adequate for this workload. No new closure engine is justified.

### Exact upstream evidence

Current source was read at openclaw/openclaw@baccc7e152916c7f4a48596b5cb544c12264ac54:

- [Triage reference](https://github.com/openclaw/openclaw/blob/baccc7e152916c7f4a48596b5cb544c12264ac54/.agents/skills/openclaw-pr-maintainer/references/triage.md): ordinary items use seven inactive days plus seven notice days. Assigned items use fourteen plus seven. Bug issues use thirty plus fourteen.
- [Stale workflow](https://github.com/openclaw/openclaw/blob/baccc7e152916c7f4a48596b5cb544c12264ac54/.github/workflows/stale.yml): the repository gate permits only openclaw/openclaw. Scheduled and targeted runs share one engine and concurrency group.
- [Lifecycle engine](https://github.com/openclaw/openclaw/blob/baccc7e152916c7f4a48596b5cb544c12264ac54/scripts/github/stale-lifecycle.mjs): authenticates notices, rechecks before effects and reads terminal results. It imports Barnacle state and response owners.
- [State owner](https://github.com/openclaw/openclaw/blob/baccc7e152916c7f4a48596b5cb544c12264ac54/scripts/github/barnacle-state.mjs): binds upstream App and actor identities, activity evidence and holds.

These intervals and identities remain upstream-specific. They are not Platform defaults.
An Arc Forge bot name or actor substitution cannot qualify this engine.
Keep the adopted upstream reference unchanged; this section records Platform applicability.

### Closure meaning and safeguards

- Administrative closure states that work is no longer tracked as active. It does not prove a fix, duplicate or completed build step.
- Fixed closure needs current behavior proof and the canonical fix. Duplicate closure needs verified overlap and retained unique evidence.
- Preserve uncertain work, security work, P0/P1 items, current ownership and explicit holds. Silence cannot release a hold or complete a Deploy record.
- Read human comments, reviews, content edits, assignment changes and PR head changes before any authorized closure. Do not substitute creation age or raw updated_at.
- Bot ratings and reviews do not prove human inactivity. A copied human notice is not an authenticated automation receipt.
- Use one authorized writer per effect. Use either a verified Barnacle label route or an authorized manual comment and close, never both.
- Reconcile an uncertain effect through its original receipt before another attempt. Read back the actor, reason, state and head where applicable.

### Activation boundary

This source decision starts no scan, warning, closure, canary, backfill or scheduler.
It grants no manual silence-based closure authority.
Reconsider at the register's review date, above 300 open items, or with evidence of a changed triage need.
A review trigger grants no activation authority.

Any later inactivity service needs Samuel's explicit approval before live effects.
Prepare it at the existing shared automation owner, not as a competing Platform bot.
Before approval, record all of these gates in the existing issue:

1. Name the repository, item types, writer, limits, stop control and proposed notice/grace policy.
2. Verify App coverage and existing credential eligibility without a new secret grant.
3. Resolve freeform holds with their owners. Preserve durable holds and unknown ownership; never infer release from silence.
4. Prove human-activity resets, security exclusions, fresh notices after policy or head changes, and complete grace periods.
5. Use one engine for schedule, targeted runs and backfill. Recheck activity, holds, head and notice immediately before effects.
6. Produce a read-only dry-run report with explicit targets, exclusions and decisions. The dry run must write no notices or labels.
7. After explicit live approval, use bounded canaries with authenticated notices and real full grace. Do not shorten clocks or switch executors.
8. Verify result reasons and actors. Keep bug closures not_planned and unlocked for retest replies; retain reopening guidance.

Preserve required CI, independent review, secrets, runtime gates and all explicit holds throughout preparation and activation.
