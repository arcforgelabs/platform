# RoboForge: official main source build

Scope: #848 / #846, Samuel's 9 November 2026 main/dev selection. This changes
only the new RoboForge server, prod-arc-haven-02 at team.arcforge.space. Widgets
remain team-widgets.arcforge.space, initial administrator samuel@arcforge.au,
guests disabled. Haven/Arc/Cato, old team.arcforge.au, customer channels and the
disabled Aegis host do not change. No unattended update campaign is enabled.

## Monitoring owners and remaining activation gates

Source wiring, not live acceptance: `ansible/playbooks/team-gateway.yml` now
requires the existing `security-agent` role before `openclaw-gateway`. Only the
Team profile opts in; customer, Haven and dormant Aegis entry points do not change.
The existing role owns pinned Wazuh/Alloy packages, manager-created per-host keys,
disabled remote commands/password enrollment, push-only metrics/logs and token
placement from the sensitive `tofu/grafana` output. Team selects its existing
Docker event listener for the already-required sandbox; this grants no socket
to coding sessions. No alternate secret route is introduced. `team-monitoring-keys`
in the secret register is planned, not issued.

The existing Grafana `alloy_hosts` input includes `prod-arc-haven-02`. Its existing
host-health rules already cover filesystem disk use (over 90% for ten minutes),
memory, CPU and post-registration host silence; do not create duplicate Team disk
rules or another node exporter. Existing Wazuh high/critical rules and notification
contacts remain the security pager. `public_pages.roboforge` adds
`https://team.arcforge.space/` through the existing Sydney synthetic owner while
retaining the old `team.arcforge.au` probe. This only proves DNS/TLS/Cloudflare
Access responds: it does **not** prove authenticated Gateway readiness.

Before the Team play changes packages or runtime, its preflight requires the
existing Gateway input/storage gate, fixed Team identity, the Wazuh manager
inventory, Team's own readable Grafana output, and TCP 1514 reachability from Team. The route check also runs during
`--check`; it is read-only. Missing inputs stop the play, rather than silently
enabling unconfigured monitoring or accepting another host's token.
The existing storage gate is imported before monitoring, not copied or moved.
Monitoring handlers are flushed and services started before Gateway deployment,
so a later Gateway failure does not leave monitoring waiting for its handlers.
The controller's `check` operation validates storage and monitoring admission
only for this monitoring slice; it skips the existing apply-only security role
and creates no agent key or package change. It is not a monitoring package plan.
The standalone security-monitoring play's behavior is unchanged.

Concrete missing/live-unverified inputs at this source revision:

- Apply the reviewed `tofu/grafana` registration through its existing gateway
  owner/Deploy route; a live `alloy_hosts` override must retain the Team row.
  Verify Team's output exists without printing it, and record key custody/rotation.
- `tofu/tailscale/policy.hujson` does **not** grant the shared
  `tag:openclaw-gateway` access to Wazuh TCP 1514. Team's assigned tailnet identity
  must be resolved by that owner before a Team-only source grant can be selected.
  Do not widen that shared tag (Haven uses it), guess an address, change dormant
  Aegis, enable password enrollment or bypass the preflight.
- The existing gateway-to-manager SSH inventory/key must work for the role's
  delegated `manage_agents` operation. Reuse that owner; no new SSH/secret grant
  is implied. Live package compatibility, enrollment and delivery remain unproved.

The broader storage/readiness contract remains a gate, not a claim of this slice:
`tofu/grafana/health.tf` has filesystem fullness rules but no md degradation, Btrfs
device-error/metadata or authenticated Gateway/real-turn rule. Resolve the G1
layout and actual Alloy collector capabilities/permissions before wiring these
through the same collector/textfile and Grafana owners. No partition/device
geometry or destructive storage operation is inferred here.

Smallest production acceptance after merge and normal deployment admission:
verify Wazuh reports this exact host connected and both services are active;
query Grafana for fresh `collector="alloy",host="prod-arc-haven-02"` root and
worktree filesystem series; prove controlled high/critical security and disk
notifications arrive outside Team, including while its Gateway is stopped.
Use the existing alert-owner test route or an isolated disposable filesystem,
never fill production storage or degrade a real array. Record the Sydney probe,
its Access-only limit, authenticated readiness, remaining storage signals and
recovery proof separately in the Deploy record. No source test substitutes for
those receipts, and no Gateway-down recovery/alert acceptance is claimed yet.

## Stock owner and frozen provenance

The deployment owner remains platform-team-gateway and the existing Ansible role;
the build/update owner is stock OpenClaw, not a new updater or the interim private
Team controller. The team host manifest freezes official main commit

b6d8eb287e0898d2c50d89abaef749e4c25ca66a (observed 9 November 2026), whose package
version is 2026.11.1. The version is not unique to this commit.

Verified upstream contracts at that commit:

- [Release channels](https://github.com/openclaw/openclaw/blob/b6d8eb287e0898d2c50d89abaef749e4c25ca66a/docs/install/development-channels.md): dev means official moving main via Git, including package-to-Git switching.
- [Update CLI](https://github.com/openclaw/openclaw/blob/b6d8eb287e0898d2c50d89abaef749e4c25ca66a/docs/cli/update.md): stock updater, dry-run/status and managed-service recovery.
- [Package manifest](https://github.com/openclaw/openclaw/blob/b6d8eb287e0898d2c50d89abaef749e4c25ca66a/package.json): exact package version and checkout-pinned toolchain.

The stock https://openclaw.ai/install.sh read on 9 November had SHA256
5b46a876404005229ee62fc2615ddeb1c3f510a434ced47dbbed06b93849c704.
Its checkout_git_openclaw_ref accepts a full commit ID, fetches that exact
object, detaches it and uses the frozen lockfile. Its source path provisions
the repository-pinned pnpm, builds UI/core and verifies the CLI before publishing
its service-user wrapper. This hash records the inspected installer, not an
immutable distribution URL; requalify a changed/cached installer before deployment.
Upstream warns against dev on production gateways. Samuel explicitly selected it
for this internal team server; matching isolated candidate proof and recovery
remain required, rather than silently selecting beta instead.

## Initial installation

Through the existing merged-main/Deploy/slot route, the role invokes the stock
installer as the service user, with no onboarding or prompts:

    bash /var/cache/openclaw-gateway/install.sh --no-onboard --no-prompt \
      --version b6d8eb287e0898d2c50d89abaef749e4c25ca66a --verify \
      --install-method git --git-dir /home/openclaw/openclaw

No npm source-spec, registry dev tag, beta bootstrap or custom build script is
used. Git is installed before the source build. The role checks exact HEAD,
official origin and no tracked source modifications before onboarding or
configuration. Its team CLI binds directly to that checkout's dist/entry.js, so
an older package on PATH cannot satisfy the release check or run role operations.
Backup scheduling and the staff/restore helpers receive that same selected
command explicitly, including every throwaway Gateway and readiness probe. Their
standalone/customer defaults remain the existing PATH command. The team-only,
root-owned /usr/local/libexec/openclaw-team-cli entry is rendered from this same
selector for the fixed operator model-login route; it never discovers a package
through PATH. This is a command binding, not another updater or privilege grant.
The golden config selects update.channel: dev. Existing installations are not
silently converted or reset by a role rerun: source drift fails closed.

Before opening ingress, qualify this exact checkout in isolation: full UI/core
build, golden configuration with Lossless/Knowledge, CLI/schema, readiness,
staff/admin sign-in and guest denial, widget rendering, a persisted real turn,
and the storage/backup/restore gates in the team plan. Record repository origin,
full SHA, package/Node/pnpm/plugin versions, installer hash, installed CLI and
actual service ExecStart/cwd plus serving revision in the Deploy record. A clean
Git checkout alone does not attest generated build bytes or the serving PID.
Source tests do not complete these live acceptance gates.

## Updates and recovery

Use stock openclaw update status and openclaw update --channel dev --dry-run
as the service user in this checkout, then the supported updater in the approved
maintenance window. A manual dev update selects current main; --tag does not
pin a Git update. Record its selected and resulting SHA, and reconcile it with a
reviewed host-manifest revision before reapplying the role. Do not claim the old
pin controls a later manual update. Keep per-deployment approval, independent
review and exact-candidate proof; no timer or automatic restart is introduced.

Before interruption capture a verified native offsite backup and independently
recoverable credentials/passphrase, retain the prior exact source/build and
service definition, and prove compatible isolated restore. If the installer or
build fails, leave ingress closed; inspect partial checkout/build state before
retrying. Never accept a partial UI build merely because the CLI works.
If an installed source pin disagrees, stop before onboarding/configuration;
inspect HEAD/origin/dirty state and the update receipt, not a forced Git reset.
Use the updater's documented verified service recovery where applicable. Failed
recovery stays stopped for inspection. Do not automatically rewind databases,
configuration or credentials; reconcile post-snapshot writes before an explicitly
approved restore. See [maintenance/recovery](openclaw-maintenance.md) and the
[team deployment gates](../plans/team-gateway.md#order). Native immutable adoption
is a separately qualified lifecycle choice, not enabled by this source build.
