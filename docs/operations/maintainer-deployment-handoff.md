# Maintainer source-to-deploy handoff (P34)

Related: [Platform #950](https://github.com/arcforgelabs/platform/issues/950).
This is the deployment reference for `platform-pr-maintainer`.
It defines a handoff, not a new deployer or approval service.
This documentation task authorizes no host deployment, restart or live proof.

## Exact upstream contract

The adopted source is OpenClaw commit
`d59f00281eb02167a86b57c42f04b2b59ed203fe`, not moving main:

- [P34 source, maintainer line 17](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/openclaw-pr-maintainer/SKILL.md#L17):
  “Peter-instructed Team updates use the [release deployer](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/update-team-server/SKILL.md);
  never edit live state outside its owner. Notify Night Watch of every
  deploy/restart; it coordinates restart timing, not update approval.”
- [Deployment owner and coordination](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/update-team-server/SKILL.md#L8-L34):
  per-deployment authority, exact owner identity, one active transaction and retained responsibility.
- [Notifications and acceptance](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/update-team-server/SKILL.md#L86-L94):
  notices at actual interruption and verified return; no speculative downtime notice.
- [Native outcome evidence](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/.agents/skills/update-team-server/SKILL.md#L153-L157):
  inspect the native receipt; observer success, deferred work and healthy old code do not prove deployment.

The complete upstream updater file has SHA-256
`ac6a53a55af0dde0331ce67867e567550befd3aff850a739179db19ffa6b69b5`.
Peter, the upstream Team deployer and Night Watch are not local services.
Do not rename them into local bots or install their interim controller.
Platform preserves the responsibility boundaries through the owners below.
It does not claim the upstream controller's receipt or recovery features exist locally.

## Select the existing owner

Start with [operations ownership](README.md), then the actual product and host runbooks.
Resolve the current coordinator from the owning issue or Deploy queue.
Record its exact session or operator identity; a display name does not grant authority.

| Target or effect | Existing owner and source | Handoff boundary |
|---|---|---|
| Provider resources or access | [Gateway access](../gateway-access.md), target `tofu/<stack>/README.md`, [tracking](../tracking.md) | `platform-tofu` or installed mint route on prod-forge-gateway; no workstation provider key |
| Automatic merge apply | [Plan workflow](../../.github/workflows/plan.yml), [delivery effects](README.md#delivery-effects) | Runner owns `APPLY_STACKS` and its Deploy record; inspect actual plans and outcomes |
| New RoboForge team host | [Team plan](../plans/team-gateway.md#order), [source build](team-source-build.md), [work stack](../../tofu/work-gateway/README.md) | Provider provisioning remains separate from fixed team lifecycle delivery |
| Team lifecycle from Haven | [Operator scope 846](../gateway-operator-route.md#team-lifecycle-scope-846), [fixed team entry](../../ansible/roles/gateway-runner/files/platform-team-gateway), [deployment owner](../../ansible/roles/gateway-runner/files/platform-customer-gateway) | Only the admitted installed identity, target, modes, reviewed main SHA, Deploy and slot |
| Declared customer Gateway | [Golden role](../../ansible/roles/openclaw-gateway/README.md#inputs), [customer stack](../../tofu/customers/README.md) | Existing `platform-customer-gateway` route; no automatic enrollment of other installations |
| Gateway hosting this agent | [Maintenance](openclaw-maintenance.md#plugin-changes), current native maintenance tool | Use admitted supervised maintenance, not a shell restart or another host's role |
| Haven protected guidance files | [Host runbook](../../hosts/prod-arc-haven/agent-guidance/README.md#source-and-missing-deployment-owner) | No admitted placement owner established by that source; stop placement until its owner resolves the gap |
| Brother-owned or unlisted host | [Maintenance scope](openclaw-maintenance.md), [archive boundary](README.md#archive-boundary) | Access is not maintenance authority; identify the commissioned route before any effect |

An executable name in source does not prove installation or live admission.
Scope `846` is a protocol selector, not an approval or Deploy record.
Its certificate route does not admit provider provisioning, minting, keys or model-login.
The exact team wire form is `846 team-MODE SHA`.
`MODE` is `check`, `layout`, `apply`, `sandbox-test` or `restore-test`.
`SHA` is the full 40-character lowercase reviewed main commit.
The installed selector invokes `platform-team-gateway MODE SHA` through its fixed sudo route.
These are documented forms, not commands to run for this task.
The separate Aegis host stays off.
Haven, Arc, Cato and the old team service stay in place under the current team plan.
Keep all explicit holds, including the held Crabbox and workstation acceptance work.

## Source-to-deploy packet

Use the existing issue and PR for source evidence.
Use the existing Deploy record and queue for live effects.
Do not create a second deployment queue or state database.
Record these fields in those owners before the effect:

1. **Authority:** link Samuel's approved goal and exact target/effect scope.
   State whether this handoff is source-only or permits a live operation.
   Name any new scope, spend, deletion, grant or security decision that still requires approval.
2. **Source:** link the PR, reviewed base/head, independent review and required exact-head CI.
   After merge, record the actual main commit and its relation to the reviewed tree.
   For OpenClaw, also record the selected stock build and product qualification evidence.
3. **Owner:** link the target runbook and exact coordinator session/operator.
   Name the installed entry, fixed target and identity route.
   Verify its current admission through that owner; do not infer it from source.
4. **Effect:** name the operation, arguments, expected change and excluded effects.
   Link the worker-owned Deploy, actual queue/job, current fingerprint and exclusive slot where required.
   Separate protocol scope, source revision and Deploy identifiers.
5. **Interruption:** record the maintenance window, affected users/work, drain owner and supported restart/recovery route.
   Link verified backup and compatible restore evidence when the product runbook requires them.
   Preserve post-snapshot writes; never automatically rewind databases, configuration or credentials.
6. **Outcome:** retain invocation identity, selected source, native result and acceptance evidence.
   Distinguish source merged, no-op, deferred, failed, restored predecessor and accepted candidate.
   Name the next owner and continuation path for unfinished work.

Keep secret values and private approval links out of the packet.
Keep confidential receipts in existing private custody; link only authorized evidence.
Repository checks and independent review remain necessary.
Zero required GitHub approvals does not remove runtime admission or human authentication.
Continue already approved delivery stages without a new routine permission request.
A source-only task does not become deployment authority because its PR merged.

## Coordination at the effect boundary

Follow [gateway locks and merges](../gateway-access.md#locks-and-merges).
The coordinator allocates one gateway job slot at a time.
`platform-role-self` holds the role lock exclusively.
Other gateway jobs retain their shared role lock and target lock.
A busy lock refuses; do not replace it, kill another job or force idleness.
Coordinate merges with an open queue owner.
Normal main merges also reach the automatic apply lane; inspect its real plans before landing.
Stop for a material effect outside task authority; do not disable CI to avoid that effect.

Send the coordinator the packet before each authorized deploy or restart.
Reconcile an existing invocation before a new request.
A notification receipt is not update approval, and approval is not a notification receipt.
Existing slot, lock, drain and runtime gates still apply.
An idle acknowledgment alone does not prove these gates passed.

Use the product owner's existing notification path for affected users.
Send one short notice immediately before admitted downtime and one after verified service return.
Do not announce downtime for preparation, a no-op, refusal or deferred work.
Report those outcomes privately to the requester and record them with the coordinator.
Do not invent a channel or bot when the notification path is missing.
Resolve that missing path with the current owner before an interruption needs it.

A timeout or disconnect leaves the remote effect UNKNOWN.
Retain the original invocation identity and inspect through the same owner.
Do not resubmit a write merely because the observer stopped.
If no supported observation path exists, report that specific gap and keep the request open.
Do not promise automatic continuation without an active supported path.

## Outcome and activation boundary

Use the actual product acceptance contract, not a generic green process status.
For the team build, [source provenance and acceptance](team-source-build.md#initial-installation)
include the installed/serving revision and useful work.
The [team plan](../plans/team-gateway.md#order) retains storage, restore, recovery and seven-day acceptance gates.
For automatic stack apply, [tracking](../tracking.md#deploys) requires the runner result and refreshed no-change plan.
For other hosts, [maintenance](openclaw-maintenance.md#stock-only-delivery) requires the applicable native and integration evidence.
Reuse valid owner evidence; investigate a concrete gap instead of repeating its acceptance suite.

Record failed and skipped cases honestly.
A restored predecessor means service recovered, not that the requested candidate deployed.
Close a Deploy only after its actual result is verified.
Source merge does not close an unfinished activation or broader build issue.
This runbook introduces no timer, unattended updater, service, credential grant or executable adapter.

## Representative no-effect proof

Validate this document as an operator decision exercise, not a gateway dry run.
`platform-team-gateway check` is not a zero-effect document check.
Its owner reads protected inputs, creates transient files and reaches the target through Ansible.
Likewise, sandbox/restore checks can apply configuration or restart a Gateway.
Do not run them merely to prove this handoff.

| Input to the operator exercise | Required handoff result | Live effect |
|---|---|---|
| This source-only P34 task; reviewed docs, no runtime request | Publish reviewed source; report activation excluded; no runtime Deploy claimed | None |
| Hypothetical team apply; source merged, no admitted identity or coordinator slot evidence | Name #848/#846 owners and missing admission; do not invoke the team route | None |
| Existing team invocation times out with no terminal receipt | Keep its identity; mark UNKNOWN; request reconciliation from the same owner, not another apply | None |
| Generic “restart Haven” proposed through the customer role | Reject the target mismatch; use Haven's native admitted maintenance owner only under applicable authority | None |
| Owner reports verified predecessor recovery after candidate failure | Report service restored on predecessor; retain the candidate request and its next action | None |

Record the exercise's actual answers and limits in PR Evidence.
A passing document exercise proves routing clarity only.
It proves no live access, lock behavior, notification delivery, backup, restart or production acceptance.
