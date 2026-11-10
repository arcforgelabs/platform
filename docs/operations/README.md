# Infrastructure operations ownership

Platform is the single active infrastructure owner (Samuel, 7 November 2026).
Do not build a replacement platform or import a predecessor wholesale. Existing
commissioned team-server, maintenance and recovery work continues unchanged.
Source consolidation does not activate a service, enroll an installation, grant
access, resume held tests or delete backup data.

## Current owners

- Resources and access: [OpenTofu](../../tofu/), [gateway route](../gateway-access.md) and [secret register](../secrets/README.md).
- Arc residual safeguards: [policy source](agent-safeguards.md), with [native Agent Guidance staging and activation gates](../../hosts/prod-arc-haven/agent-guidance/README.md). Source only; no Haven protected-file deploy owner is admitted yet.
- OpenClaw setup: [golden Gateway role](../../ansible/roles/openclaw-gateway/README.md),
  [team plan](../plans/team-gateway.md), [maintenance #848](https://github.com/arcforgelabs/platform/issues/848).
- Support, backup and recovery: [maintenance runbook](openclaw-maintenance.md).
- Monitoring: [Grafana stack](../../tofu/grafana/), Alloy in
  [security-agent](../../ansible/roles/security-agent/README.md),
  [monitoring plan](../plans/monitoring-plan.md), issue #155.
- Security detection: [Wazuh](../../ansible/roles/wazuh-manager/README.md).
  Keep reports and incident evidence in their existing private custody. Do not
  create a security team or repository merely to consolidate source. Company
  reporting policy remains [business SECURITY.md](https://github.com/arcforgelabs/business/blob/master/SECURITY.md).
- Workstations and backups: [workstations](../workstations.md),
  [rebuild](../workstation-rebuild.md) and the existing workstation role.
- Process diagnostics: [ps-redacted.sh](../../scripts/secrets/ps-redacted.sh).
  It masks known secret-looking arguments; it is not a guarantee that arbitrary
  process content is safe to share. Never publish raw argv or environments.

## Transfer ledger

Audited source snapshots (7 November 2026):

| Repository | Source commit | Disposition |
|---|---|---|
| infrastructure | `f482c7a76c2096ced9c491773a547d4e217314d0` | Transfer needed safety helpers; reuse Platform monitoring, security, backup and workstation owners |
| openclaw-deploy | `1dcbb948d15a8fab463b77fe67110f4d4eb947cb` | Transfer supported baseline and reusable maintenance safety, not a second installer |
| openclaw-host-operations | `aeefab332aada6302814ba6f1e96e479f22f3bbf` | Preserve PR1 reference; do not install incident scripts or old system-unit updater |
| arc-forge-runtime | `cc73aa1c592eba0ffd55d506c708b80aef34f665` | Leave trial platform, old model broker, NetBird/WireGuard installers and obsolete provider code behind |

Moved/adapted:

- `infrastructure/scripts/secrets/ps-redacted.sh` → same Platform path; source
  SHA-256 `f75af31d2228ffe75bc61f8679b6e51273deccf5c2338e3195e441197836d7ec`.
  Independent review found API-key header leakage; Platform masks credential
  headers and shell-quoted header arguments, with a real `/proc` regression.
  Result SHA-256 `ebee94523b186869b00dc24fa057b520b70fe0d77c33da5e07f531ac79508865`.
- `openclaw-deploy/profiles/gateway-baseline.md` → existing
  `ansible/roles/openclaw-gateway/templates/golden.json.j2`: stock ten-minute
  `mcp.sessionIdleTtlMs`, protected in the existing rendered-profile test.
- `openclaw-deploy/support/{managed-updates,plugin-changes}.md` and host-operations
  recovery lessons → [maintenance runbook](openclaw-maintenance.md), with obsolete
  blanket customer/enrollment claims, runtime commands and contribution authority removed.

Retained, not duplicated: all existing Platform OpenBao, Wazuh, Grafana/Alloy,
golden Gateway, workstation and recovery code/tests. The legacy Prometheus,
Alertmanager, monitoring deploy scripts and retired backup-vault configuration
are not imported: Platform #155 and #751 document the newer owner/deletion lane.
Do not treat predecessor README claims that prod-monitoring still exists as proof.
Business's old `infrastructure/openclaw/haven-host-ops` copy claim is not evidence;
that tree is empty in the audited snapshot.

## Archive boundary

Archiving is read-only retention, not deleting installed files or history. The
parent portfolio lane owns archive actions. Before treating any archive as a
completed consumer cutover, record these edges and any unresolved checks:

- Host-operations PR1 must remain reachable at its exact head commit; see the
  [reference](openclaw-maintenance.md#historical-recovery-reference-not-an-installer).
- [Installed workstation utilities](../workstation-utilities.md) now have Platform
  source custody. Three running libvirt guests still need their lifecycle/runner
  rebuild route verified before claiming a completed infrastructure cutover.
- Haven restart proxy is absent; dated manifests record Haven and Wit retirement.
  No current proxy consumer was established; leave proxy/overlay source behind.
  Wit/Horizon live proxy state was not independently checked.
- [Haven Crabbox drop-in](../../hosts/prod-arc-haven/systemd/README.md) now has a
  Platform owner; OpenBao remains the sole environment-file generator.
- openclaw-deploy PR37 proposes an unverified Wit serve guard; preserve its
  question, not a root watchdog. Infrastructure PR443 proposes B2-to-R2 Perforce
  migration; copy/switch/restore were not performed, so preserve the current
  Platform backup owner and its open acceptance work.
- Brother-owned installations have no standard automatic service/deploy lane.
  Their credentials, installed integrations and commissioned maintenance remain
  intact. A source move never authorizes a stop or reinstall.
- ClawRouter retains its service owner. [Clownfish retirement](clownfish-retirement.md)
  removes the former bot path under Platform #906. Do not restore its workers or schedules.
  Final live removal and archive status require the evidence in that issue.

No production acceptance, provider read or installed-consumer retirement is
claimed by this source inventory. Historical source links remain provenance,
not directions to resume obsolete work. Track remaining gaps in Platform #872.

## Maintainer deployment handoff

The [P34 handoff](maintainer-deployment-handoff.md) defines source evidence, runtime
authority, owner coordination and outcome records for `platform-pr-maintainer`.
It reuses the owners above. It installs no deployer and authorizes no restart.

## Delivery effects

The merge workflow invokes the admitted apply lane for
tofu/docs-site tofu/tailscale tofu/xforge-b2 on every main merge. Workflow
execution alone is not a new activation: a verified no-op is part of normal
approved source delivery. Inspect the actual prior/main results and changed
stack inputs before landing, then verify the new main run. If it proposes a
material effect outside the task authority, stop and report that concrete effect.
Keep normal required checks; do not disable the workflow or bypass its gates.
