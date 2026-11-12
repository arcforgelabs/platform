# Infrastructure operations ownership

Platform is the single active infrastructure owner (Samuel, 7 November 2026).
Do not build a replacement platform or import a predecessor wholesale. Existing
commissioned team-server, maintenance and recovery work continues unchanged.
Source consolidation does not activate a service, enroll an installation, grant
access, resume held tests or delete backup data.

## Current owners

- Resources and access: [OpenTofu](../../tofu/), [gateway route](../gateway-access.md) and [secret register](../secrets/README.md).
- Arc safeguards: [draft additions for Arc's workspace AGENTS.md](agent-safeguards.md). Source only; nothing is installed.
- OpenClaw setup: [recommended Gateway role](../../ansible/roles/openclaw-gateway/README.md),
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
| tools | `61337db` (11 November 2026) | Sunset (Samuel, 11 November): recovery playbook → [platform-gateway-recovery](../../.agents/skills/platform-gateway-recovery/SKILL.md); product items → their product repositories; generic tools → upstream or official vendor tools; business items → business; personal items → Samuel's account; the rest is left in Git history |
| marketplace | `2de899a` (11 November 2026) | Sunset with tools: Field payload → field; third-party payloads → official vendor servers; explainer catalogue → business with the private plugin |

Sunset of tools, infrastructure and marketplace (Samuel, 11 November 2026):
the sort and its order are on the
[sunset plan page](https://claude.ai/artifact/A3EnjpHAHXyR5hr9rVRMn2).
Workstation setups (X Forge and the Framework laptop) go to Samuel's personal
account, not Platform (Samuel's card, 11 November). The Platform workstation
role and its utility copies leave in a later pull request, after the personal
repository holds them. Archive happens only after the edges below are cleared
and Samuel's typed go; no repository is hard-deleted.

Live edges still on tools: the `connect.arcforge.au` Cloudflare Worker deploys
from it (its delete needs a Deploy record), the
arcforge-private Claude plugin is built from it, and Arc reads its
`arcforge-pr-maintainer` skill by pointer. The `hooks.arcforge.au` Worker
(Sentry to ClickUp) was deleted on 11 November 2026; its token revokes are
still open on Deploy #1047.

Moved/adapted:

- `infrastructure/scripts/secrets/ps-redacted.sh` → same Platform path; source
  SHA-256 `f75af31d2228ffe75bc61f8679b6e51273deccf5c2338e3195e441197836d7ec`.
  Independent review found API-key header leakage; Platform masks credential
  headers and shell-quoted header arguments, with a real `/proc` regression.
  Result SHA-256 `ebee94523b186869b00dc24fa057b520b70fe0d77c33da5e07f531ac79508865`.
- `openclaw-deploy/profiles/gateway-baseline.md` → existing
  `ansible/roles/openclaw-gateway/templates/recommended-setup.json.j2`: stock ten-minute
  `mcp.sessionIdleTtlMs`, protected in the existing rendered-profile test.
- `openclaw-deploy/support/{managed-updates,plugin-changes}.md` and host-operations
  recovery lessons → [maintenance runbook](openclaw-maintenance.md), with obsolete
  blanket customer/enrollment claims, runtime commands and contribution authority removed.

Retained, not duplicated: all existing Platform OpenBao, Wazuh, Grafana/Alloy,
recommended Gateway, workstation and recovery code/tests. The legacy Prometheus,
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

## Delivery effects

Merge publishes source; it does not deploy. CI runs checks
only; plans are hand steps on the gateway. Cut each deployment explicitly through the existing
[manual gateway route](../gateway-access.md#manual-deployment-cuts), with selected
reviewed main source, a named target and a Deploy record. Preserve required
checks, runtime admission and existing holds. Verify each actual deployment
result; source publication alone proves no production activation.

[Emergency stop #960](https://github.com/arcforgelabs/platform/issues/960)
paused the combined workflow before source separation. Reconcile old effects
before restoring the read-only workflow; do not restore its former apply jobs.
