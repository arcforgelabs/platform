# Platform preparation and landing

Related: [Platform #97](https://github.com/arcforgelabs/platform/issues/97) and
[Octopool #891](https://github.com/arcforgelabs/platform/issues/891).

## Qualification result — 10 November 2026

Platform uses its existing maintainer route through stock `octopool gh`.
It does not use a renamed OpenClaw `scripts/pr` engine.
The [Tools selector](https://github.com/arcforgelabs/tools/blob/main/.agents/skills/arcforge-pr-maintainer/SKILL.md)
selects the transport. Platform owns its checks and this qualification.

| Choice | Platform result | Boundary |
| --- | --- | --- |
| P18: inherited CI | No supported exception qualified | Keep failed required checks blocked |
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
Platform does not contain that closure. A command-name substitution would omit those guards.
Do not copy the engine or create a generic wrapper.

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
Its required checks bind GitHub Actions App `15368`:
`context`, `static`, `plan`, `role-test`, `box-policy`, `secret-scan`.
Strict required checks remain enabled. Approval count is zero.
Independent source review remains a separate requirement.

Owners: [`tofu/github/main.tf`](../../tofu/github/main.tf),
[GitHub stack runbook](../../tofu/github/README.md),
[Octopool runbook](../../tofu/octopool/README.md),
[proof standard](../proof-standard.md) and [operations ownership](../operations/README.md).
Re-read current rules before each landing. This dated snapshot is not an authority token.

## Prepare the actual Platform change

1. Read the issue, current owners, repository rules and PR template.
2. Confirm scoped publication and landing authority.
3. Inspect the worktree and origin before edits.
4. Complete focused proof and commit the complete change.
5. Run local ClawSweeper on the clean committed range.
6. Resolve findings and retain the reviewed base, head and report.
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
Preserve runtime admission, coordinator slots, locks and existing holds;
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

## P18–P20: inherited CI does not create a Platform bypass

Preserve concrete baseline evidence when a failure is unrelated.
Record the head, failed run and attempt, failed jobs, baseline and source comparison.
Unknown or PR-caused failures need investigation and repair.
Do not rerun CI only to obtain green.

OpenClaw's delegated exception requires its native evidence verifier and a
CI-only rule for `openclaw/ci-gate`, with the named publisher and live bypass authority.
Platform instead has six checks in a mixed repository ruleset.
The protected CLI also refuses `gh pr merge --admin` under active rewrite rules.
Neither an admin capability nor a scoped land instruction supplies the missing verifier.

No Platform inherited-CI exception is qualified here.
Keep failed required checks blocked and report the unsupported capability.
Do not rename `openclaw/ci-gate`, fabricate `security-fast`, copy an evidence schema,
substitute credentials or widen grants.
Product findings, required review and security remain non-waivable.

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
No live inherited-CI bypass, auto-merge completion or uncertain network mutation was exercised.
The delivering PR records real exact-head CI and ordinary merge evidence separately.
Full P18–P22 acceptance remains open until each unsupported branch has an approved owner and proof.
