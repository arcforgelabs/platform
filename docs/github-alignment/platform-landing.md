# Platform preparation and landing

Related: Platform #97 and
Octopool #891.

## Repository wrapper

The [maintainer skill](../../.agents/skills/platform-pr-maintainer/references/landing.md#checkout-and-source)
describes the repository-shipped `scripts/pr` port. The wrapper uses only the ordinary
protected route below. The dated transport qualification is not evidence that the
wrapper or the operator environment completed a live run.

## Qualification result — 10 November 2026

Platform uses its existing maintainer route through stock `octopool gh`.
Platform uses the scoped port above; it does not vendor the full upstream engine.
The project [Platform PR maintainer](../../.agents/skills/platform-pr-maintainer/SKILL.md)
selects the transport. Platform owns its checks and this qualification.

| Choice | Platform result | Boundary |
| --- | --- | --- |
| P18: inherited CI | Upstream decision policy; head-pinned REST squash by a writer with bypass on CI-only ruleset `ci-gate` | Active after the `tofu/github` apply; [inherited CI](#p18p20-inherited-ci-exception) |
| P19: review and security | Independent review and all required checks remain | CI attribution never waives these gates |
| P20: authority | Local caller is `IAMSamuelRodda`; repository reports admin capability | Capability does not supply task authority |
| P21: preparation | Existing Git, local review, Platform CI and protected CLI | No native review/preparation receipt is claimed |
| P22: auto-merge | Installed client accepts the protected argument shape | Repository `allow_auto_merge=false`; live completion is not qualified |
| P43: uncertain effects | Retain the original attempt; inspect remote state before another write | No native recovery command or receipt is invented |

This is a bounded qualification, not full P18–P22 activation.
Normal exact-head squash delivery remains available after every required check passes.
Do not enable auto-merge or change a ruleset as part of this procedure.

### Exact upstream evidence

Read these files at OpenClaw commit `d59f00281eb02167a86b57c42f04b2b59ed203fe`:

| Source | SHA-256 |
| --- | --- |
| [`scripts/pr`](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/scripts/pr) | `6de95a1078b9c542468e519ce6f57dca16b84fa593bc273254fec62b7eb61faf` |
| [`landing.md`](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/openclaw-pr-maintainer/references/landing.md) | `f89dbda56c499cd2623a319a5f8aca976b1f8ebbe568a9400181362eb301f7f3` |
| [`github-transport.md`](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/docs/reference/scripts/github-transport.md) | `23c319d9c6a4ea9f3d62136bf8c2f7b61c108707b4176c806a0156d3facfd2a8` |
| [`landing-recovery.md`](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/openclaw-pr-maintainer/references/landing-recovery.md) | `0fe77bb1eae04a219f6efc3d2f2ee98cde350b550a78bccda310fe8ca68e6f70` |
| [`pr-tooling.md`](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/docs/reference/scripts/pr-tooling.md) | `4ae176f2d3f1d3983eeae7e8a03e5476642402d6622e067d534ce76c8488905d` |

The read route was stock `octopool gh api repos/openclaw/openclaw/contents/PATH?ref=COMMIT`
with `Accept: application/vnd.github.raw+json`. The client selected its documented local fallback.

Upstream preparation depends on its complete trusted wrapper, helper inventory,
review artifacts, workflow binding, dependency custody and product check owners.
Platform does not vendor that full engine or its product workflow. Its scoped port is
specific to this repository: it binds review evidence to the PR head and uses Platform's
`platform/ci-gate` rule and protected client. It does not provide the upstream dependency,
product-check or recovery workflows. Do not substitute a bare command-name mapping or
create a generic cross-repository wrapper.

The installed client reports Octopool source
[`447ca6e9cdb62b0db9b0687d14288c7ced7ebfbd`](https://github.com/openclaw/octopool/tree/447ca6e9cdb62b0db9b0687d14288c7ced7ebfbd).
Its observed executable SHA-256 is
`e753beb24f2871b83c38d9d39ac78294aaa78925c21e6d9ad973fef9c54715db`.
The clean Octopool source checkout has that origin and commit.
The executable hash identifies the tested bytes; it is not a reproducible-build claim.

### Live observations

Fresh protected reads found repository ID `1409878220`, private visibility,
base `main`, squash enabled and auto-merge disabled.
The caller read returned `IAMSamuelRodda`, numeric ID `7961255`.
Private reads use the documented caller-authenticated fallback, not the public relay.
The relay holds no publication credential.

Effective branch rules name repository ruleset `24701994`.
Its one required check is `platform/ci-gate` from GitHub Actions
(`tofu/github/main.tf`). Strict required checks are off. Approval count is zero.
Independent source review remains a separate requirement.

Owners: [`tofu/github/main.tf`](../../tofu/github/main.tf),
[GitHub stack runbook](../../tofu/github/README.md),
[Octopool runbook](../../tofu/octopool/README.md),
[Platform Testing](../../.agents/skills/platform-testing/SKILL.md) and [operations ownership](../operations/README.md).
Re-read current rules before each landing. This dated snapshot is not an authority token.

## Prepare the actual Platform change

1. Read the issue, current owners, repository rules and PR template.
2. Confirm scoped publication and landing authority.
3. Inspect the worktree and origin before edits.
4. Complete focused proof and commit the complete change.
5. Optionally run local ClawSweeper on the clean committed range; its availability or verdict is not a separate merge gate.
6. Complete required independent review, resolve actionable findings, and retain the reviewed base, head and report.
7. Publish through `octopool gh` with a real PR body file.
8. Retain the PR number, URL, base repository and pushed head.
9. Read fresh PR metadata and checks for that exact head.

Read-only observation examples:

```sh
octopool --version
octopool gh api user --jq '{login,id}'
octopool gh api repos/arcforgelabs/platform -H 'Cache-Control: max-age=0' \
  --jq '{id,private,default_branch,allow_auto_merge,allow_squash_merge,permissions}'
octopool gh api repos/arcforgelabs/platform/rules/branches/main \
  -H 'Cache-Control: max-age=0'
octopool gh pr view "$PR" -R arcforgelabs/platform \
  --json url,state,isDraft,baseRefName,headRefOid,mergeable,mergeStateStatus,autoMergeRequest
octopool gh pr checks "$PR" -R arcforgelabs/platform --required
```

Bind each check to the pushed head and its actual publisher.
Inspect paginated `commits/HEAD/check-runs` and any commit statuses when needed.
A matching name from another App does not satisfy the required check.
Missing checks, pending checks, stale attempts and failed checks are not success.
`PR context` validates the body, not the correctness of the change.

After any substantive head change, refresh review and affected proof.
Retain valid unchanged-input evidence, but never present old CI as current-head success.
A conflict or strict-check refusal can require a base refresh.
Do not rebase only because main advanced.

Landing publishes source; it does not cut a deployment. Before landing,
inspect the actual workflow and confirm it retains required validation and
read-only plans without automatic apply, publish or installation effects.
Do not add or restore such effects as part of ordinary source delivery.
Every deployment is a separate explicit [manual gateway cut](../gateway-access.md#manual-deployment-cuts)
from selected reviewed main source, with a named target and Deploy record.
Preserve runtime admission, locks and existing holds;
source review, CI or merge authority alone does not authorize that cut.

## Ordinary protected landing

Use only the reviewed full head SHA.
Keep an attempt record in the existing task evidence before dispatch.
Record the PR, head, method, authority, review, check evidence and exact command.
Keep stdout, stderr and the process result private until sanitized.

With all required checks successful, the existing ordinary route is:

```sh
OCTOPOOL_DIAGNOSTICS=1 octopool gh pr merge "$PR" -R arcforgelabs/platform \
  --squash --match-head-commit "$REVIEWED_HEAD" \
  --subject "$INSPECTED_SUBJECT" --body-file "$ABSOLUTE_BODY_FILE"
```

The protected client pins the immediate squash request to that head.
Do not add `--admin`, select raw `gh`, or remove rewrite protection.
A provider refusal remains a refusal.

Verify remote `MERGED`, the landed SHA and reachability from authoritative main.
Compare the landed tree with the expected reviewed result.
For a changed base, inspect the reconstructed merge result instead of assuming tree equality.
Verify the resulting main workflow's validation and read-only plan results;
do not invoke an apply, including a no-op apply, to complete source landing.
Reconcile any old or uncertain deployment effects under their original Deploy
before restoring the read-only workflow after the separate #960 stop.
Record any separately authorized manual deployment and its verification on
its own Deploy. Neither a local test, merge response nor passing main plan
proves that the selected source is deployed.

## P22: supported shape, inactive repository feature

The installed protected client accepts numeric PR, `--squash --auto`,
`--match-head-commit SHA`, explicit `--subject` and `--body-file`.
The isolated probe proves this shape, text protection and head preservation.
It does not prove GitHub acceptance, waiting or merge completion.

Platform currently reports `allow_auto_merge=false`.
Do not submit an auto request just to provoke that known refusal.
An independently authorized repository-owner change must precede live acceptance.
That change must preserve all required checks and review/security gates.

After such activation, one authorized real PR must prove the complete lifecycle:

- Submit the protected auto shape once with its reviewed head.
- Retain the original attempt even when the response is lost.
- Observe fresh PR head, request, checks and merge state with one owner.
- Verify remote merge, actual merged head, landed tree and main ancestry.
- Record any collaborator push as head drift, not the originally reviewed head.

An accepted request or successful child exit is not completion.
Do not replace the head while an accepted or uncertain request remains unresolved.
The CLI head precondition applies at submission, not throughout GitHub auto-merge.
Protected auto-cancellation is not qualified by this installed route.
If retirement requires an unsupported command, stop for the existing route owner.
Do not replace cancellation with immediate merge.

## P18–P20: inherited CI exception

Upstream lets a maintainer land a PR whose only red is a failure that main
already has. Platform uses the same decision policy
([landing](../../.agents/skills/platform-pr-maintainer/references/landing.md#authorized-pre-existing-failures))
with the same three parts, in Platform's shape:

| Upstream part | Platform part |
| --- | --- |
| `pr-failure-report` job and its table in the `openclaw/ci-gate` summary | The same job and scripts in `.github/workflows/ci.yml`; table in the `platform/ci-gate` summary. Baseline: newest completed push run on main (every lane runs on each main push) |
| Known-main-red allowance in the gate (Vitest, tsgo and oxlint signatures only) | Not copied: no Platform lane makes those signatures, so the allowance can never fire |
| CI-only ruleset with only `openclaw/ci-gate`, and a live pull-request bypass | Ruleset `ci-gate` in `tofu/github/main.tf`: only `platform/ci-gate` (app 15368); bypass for the existing administrators, pull requests only |
| `scripts/pr merge-run --admin-evidence --confirmed-operator-admin` | No engine copy. Evidence comment, then one head-pinned REST squash merge (below) |

### When the exception applies

All of these must be true. Otherwise keep the PR blocked.

1. **Authority.** A scoped maintainer instruction to merge despite unrelated
   CI, or a standing land scope once every failure is attributed. Do not ask
   for magic words or a second approval. A readiness question is not land authority.
2. **Attribution.** Every failed job is attributed to main:
   - `pre-existing` in the classification table: Platform lanes have no
     signature parser, so each row says "job name only". Compare the failing
     step and test names with the cited main run and job first.
   - Or a maintainer's concrete attribution of the named failures and why they
     are unrelated, consistent with the PR's changed paths.
   - `new` or `unknown`: the failure is the PR's until shown otherwise. Fix it.
     A PR-caused lint, type or test failure never qualifies.
3. **Other gates.** `security-fast` passed on the exact head. Independent
   review is complete. No required thread is open. Never waive these.
4. **Capability.** The writer can bypass ruleset `ci-gate`
   (`current_user_can_bypass` is `always` or `pull_requests_only`). Bypass is a
   capability, not approval. Never add grants, change permissions or swap credentials.

### Record, then merge once

Before the merge, post one PR comment that records: the authority (link to
the instruction), the reviewed head SHA, the failed run ID and attempt, each
failed job with its main run and job ID and the reason it is unrelated, and
the `security-fast` result. Do not call failed CI green.

```sh
octopool gh api "repos/arcforgelabs/platform/rulesets?includes_parents=false" \
  --jq '.[] | select(.name=="ci-gate") | .id'
octopool gh api "repos/arcforgelabs/platform/rulesets/$CI_GATE_RULESET_ID" \
  --jq '{name, enforcement, current_user_can_bypass}'
octopool gh api -X PUT "repos/arcforgelabs/platform/pulls/$PR/merge" \
  -f sha="$REVIEWED_HEAD" -f merge_method=squash \
  -f commit_title="$INSPECTED_SUBJECT" -F commit_message=@"$ABSOLUTE_BODY_FILE"
```

The `sha` field pins the merge to the reviewed head, as upstream's protected
REST merge does. Do not use `gh pr merge --admin`; the protected client
refuses it. A refusal stays a refusal: retain it and use P43, never a retry
through another route. Verify the merge as in [ordinary landing](#ordinary-protected-landing).
Repairing main stays a separate job; it is not a landing prerequisite.

Until the `tofu/github` apply creates ruleset `ci-gate`, no writer has the
capability above. Keep failed required checks blocked until then.

## P43: reconcile the original uncertain effect

A timeout or nonzero result can follow a completed remote effect.
Keep the original attempt, diagnostics and any request identifier.
Do not repeat merge, publish a replacement PR, change transport or delete evidence.

Use fresh read-only observations of the same PR:

1. Verify repository, base, head, state, merge commit and auto request.
2. Inspect timeline and main history if the response or head is uncertain.
3. If merged, verify actual merged head, tree and main ancestry.
4. If auto remains active, retain the same attempt and continue observation.
5. If open without auto, preserve uncertainty until the original effect is resolved.

An absent auto request alone does not prove an earlier request never executed.
A new write needs a confirmed terminal outcome and current exact-head admission.
If certainty is unavailable, stop with the retained attempt and route-owner blocker.
The native OpenClaw `merge-recover` command has no Platform equivalent here.

If a managed publisher owns an attempt, inspect its original `requestId` with that owner.
Do not retry it through Octopool.
Retain locks and any worktree with an active or unknown owner.
Never remove the current session worktree or clear another operation's state.

## Focused installed-client proof

```sh
python3 -I scripts/github-alignment/test-platform-landing.py \
  --octopool "$HOME/.local/bin/octopool"
```

The four tests use a private HOME, an active synthetic rewrite rule and a
capture-only native backend through Octopool's existing backend selector.
They do not load real auth or contact GitHub.
They prove protected auto dispatch, refused unsafe shapes, policy failure closure,
and one dispatch after a synthetic child failure.
They do not implement or simulate GitHub's check or auto-merge engine.

The test value gate is the installed integration contract.
A wrong installed binary, lost SHA, disabled protection or blind replay fails the probe.
Upstream unit tests own the engine; this probe qualifies the executable selected on this host.
No production export or test-only production hook was added.
This is new qualification, not a repaired production defect; no red-base bug claim is made.

## Activation boundary

This source installs no client, plugin, service, scheduler, policy, credential or setting.
It copies no OpenClaw engine and grants no authority.
Existing deployment holds remain in force, including paused Crabbox repair validation.
No live inherited-CI merge, auto-merge completion or uncertain network mutation was exercised yet.
The first real inherited-CI landing proves P18 live; record it on its PR.
The delivering PR records real exact-head CI and ordinary merge evidence separately.
Full P21–P22 acceptance remains open until each unsupported branch has an approved owner and proof.
