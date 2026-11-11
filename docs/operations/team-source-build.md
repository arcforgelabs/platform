# RoboForge: official main source build

Scope: #848 / #846, Samuel's 9 November 2026 main/dev selection. This changes
only the new RoboForge server, prod-arc-haven-02 at team.arcforge.space. Widgets
remain team-widgets.arcforge.space, initial administrator samuel@arcforge.au,
guests disabled. Haven/Arc/Cato, old team.arcforge.au, customer channels and the
disabled Aegis host do not change. No unattended update campaign is enabled.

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

Through the existing merged-main/Deploy/lock route, the role invokes the stock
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
The recommended setup selects update.channel: dev. Existing installations are not
silently converted or reset by a role rerun: source drift fails closed.

Before opening ingress, qualify this exact checkout in isolation: full UI/core
build, recommended setup with Lossless/Knowledge, CLI/schema, readiness,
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
