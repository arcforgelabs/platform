---
name: platform-gateway-recovery
description: Recover an Arc Forge OpenClaw Gateway through its admitted route: get the kit, diagnose, repair the edge, recover keys, rebuild and restore.
---

# Platform Gateway recovery

Use this when a Gateway does not answer or its recovery route fails.
Read `AGENTS.md`, `docs/gateway-access.md` and `docs/tracking.md` first.
The host role and stack runbooks own their exact commands:
`ansible/roles/openclaw-gateway/README.md` and `tofu/customers/README.md`.
Use the current runbook when an older recovery note disagrees.

## Scope and controls

- Reuse the existing order, target, journal and recovery coordinator.
  An authorized target instruction covers its included code, deploy and verification.
  Do not ask for another go line, pasted bundle or GitHub Deploy issue.
  Ask only for a missing decision or a material change in target, effect or risk.
- Installed runtime gates still apply. Leave physical key use to the person.
  A connection fault or missing claim does not prove another key touch is needed.
- Diagnose with admitted installed readers. A candidate Ansible check can run
  privileged code; its name does not make it a harmless read.
- Keep host pins, source binding, locks, secret custody and required review/CI.
  Privileged provider writes run on prod-forge-gateway through installed owners.
  No general shell, alternate identity, sudo password or borrowed credential.
- Keep the existing job ID for a failed or uncertain effect. Read its receipt
  before any next action. Never replay unknown effects or fabricate activation.
- Never print, paste or commit a secret. Use file or vault names only.
  Preserve data and recovery state. Restore into a spare target first.
- Source merge is not installation or live acceptance. Record each separately.

## The six recovery functions

All six remain necessary. A source path is not a proved recovery path.
Use an approved test target to establish its actual capability.

### 1. Get the kit

Read the existing Platform checkout and its recovery guides.
Reuse the checkout or its normal worktree workflow; do not clone it again.
If none exists, obtain Platform through the approved repository setup route.
This step needs no call to the failed Gateway.

### 2. Diagnose with admitted reads

Determine which host owns the Gateway and which installed route admits the operator.
Do not assume customer hosts are on the tailnet.
Customer deployment uses its own Cloudflare Access SSH tunnel and pinned host key.
See `docs/gateway-access.md` and `docs/gateway-operator-route.md`.
No direct customer SSH or unrestricted sudo follows from this skill.

Read existing job and journal receipts through the installed operator route:
`job-read <id> 0` and `job-journal-read <journal name>`.
Use installed fixed status readers only when they exist and admit this target.
Do not assume a newly merged reader is installed.
A missing diagnostic reports a capability gap, not permission to run candidate code.

Record the job ID, exact SHA, failed phase, sanitized error and next bounded fix.
State when the receipt cannot identify the cause.
A missing activation receipt stays unverified even when installed bytes match.

### 3. Repair the edge

First inspect the public response and admitted tunnel/status evidence.
An Access redirect alone does not prove the origin is healthy.
DNS, Access or tunnel changes are live changes, not read-only diagnosis.
Repair their source owner and use the existing reviewed deployment route.
Do not restart a service through an invented shell command.
If the installer blocks its own repair, identify a supported recovery owner.
Do not retry the refusal through another identity or transport.

### 4. Recover keys

Use `docs/secrets/register.toml` and the relevant stack guide for custody and scopes.
Read metadata, never secret values.
The existing mint or placement owner handles reissue and rotation on the gateway.
Keep plan and apply slots separate.
A lost connection or missing timing claim is not evidence that a key needs rotation.
Use the current order only when it includes the actual credential change.

### 5. Rebuild from code

Select the named target and exact reviewed main commit under the existing order.
Use the current customer or workstation runbook, not raw Ansible from a workstation.
The admitted provisioning and role owners retain their own locks and native gates.
A check, install and activation are distinct outcomes.
Follow the legacy first-rollout section in `docs/gateway-access.md` where applicable.
Do not infer activation from a source floor, current symlink or old Ansible exit.
Reconcile a failed or unknown install before selecting any continuation.

### 6. Restore data

Follow the host role and approved restore plan for the named backup and spare target.
The customer `restore-test` owner creates a backup and a temporary restored Gateway;
it is not a harmless read and is not a production restore command.
Verify restored data before any approved switch or service stop.
Do not assume backup timing, retention or restore syntax from an old note.
Keep #486 and the current restore runbook as evidence owners where applicable.

## Proof and handoff

Keep source tests, installed-byte checks and live recovery results separate.
The role has run on hosts; that history does not prove this target or cut.
Report the exact receipt and remaining capability gap.
The existing recovery coordinator retains live serialization until an accepted handoff.
A new source candidate or another key touch does not resolve an unverified recovery route.
