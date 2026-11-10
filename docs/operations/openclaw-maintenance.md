# OpenClaw maintenance and recovery

Platform owns reusable host operations and support procedures. Existing installed
Gateways are not enrolled into automatic deployment by moving source here. Eli
and Caleb use their own credentials; access is not a maintenance agreement.

## Stock-only delivery

Use published stock OpenClaw through the installation's supported updater. Never
copy patches into an installed package or reactivate the old runtime/model broker.
A defect goes through a stock setting, an approved plugin, a supported host change,
or a pin pending a stock release. Upstream contributions need separate approval.
Record exact package integrity, Node/plugin versions, required integrations,
management scope, target and maintenance window in the owning Platform issue.

Before activation, prove the exact candidate on an isolated matching installation.
Capture a fresh verified native backup of global and every agent database, config,
plugins and runtime dependencies. Prove restore and downgrade compatibility; retain
and reconcile writes after the snapshot. Never automatically rewind a database,
configuration or credential. A saved package directory alone is not recovery.
Use the actual supervisor, not a remembered unit name. Haven's old system-unit
upgrader and one-shot compact timer are historical, not its current user-unit lane.

Acceptance is useful work: native readiness, a real chat with persisted readback,
each required integration's authorized safe check, existing and fresh workers,
backup/replication recovery and the original regression cases. Record skipped cases
as untested and background cycles as pending until observed. Stop expansion on a
new required-workflow regression; source checks are not live acceptance.

General proof principles are in the [proof standard](../proof-standard.md).
This page keeps the exact-candidate, backup, native-updater and useful-work rules.

## Plugin changes

Do not reinstall the same version merely to refresh metadata on a live Gateway.
The 2026.9.8 incident showed an explicit plugin lifecycle action could supersede
prepared turns even with reload disabled. Check the selected release against
[upstream #144291](https://github.com/openclaw/openclaw/issues/144291) before
assuming that behavior is fixed.

Where the defect remains, use the approved drained maintenance route for that
installation, install with the Gateway stopped, then start once and verify native
readiness, the loaded version, a real tool call and a real chat. Preserve any
actual backup/replication service ownership. Never stop an inferred Litestream unit
or use a host's historical system-unit commands. The Gateway hosting an OpenClaw
agent uses its admitted maintenance tools, not a shell restart from that agent.
A failed readiness check means inspect first, not restart repeatedly.

## Backup and recovery owners

- Gateway native backup setup: [role tasks](../../ansible/roles/openclaw-gateway/tasks/backups.yml).
- Isolated restore gate: [restore-test.py](../../ansible/roles/openclaw-gateway/files/restore-test.py)
  and its [tests](../../ansible/roles/openclaw-gateway/tests/test-restore-test.py).
  This is an explicit admitted test, not permission to run it on Haven or a brother's host.
- Team and maintenance recovery remains with [team gateway](../plans/team-gateway.md)
  and [maintenance issue #848](https://github.com/arcforgelabs/platform/issues/848); preserve their commissioned work.
- OpenBao snapshots/restore: [role](../../ansible/roles/openbao/README.md) and
  [restore drill](../../scripts/openbao/restore-drill.sh).
- Workstations: [rebuild](../workstation-rebuild.md), [workstations](../workstations.md)
  and [workstation role](../../ansible/roles/workstation/).

A backup is not a recovery claim until the relevant restore has passed. Verify the
current store, namespace, passphrase custody, residency and recovery artifact for
each installation. The old infrastructure backup page contradicts later incident
proof and must not be copied as current state. Do not delete old backup objects or
private incident artifacts as part of source consolidation.

## Historical recovery reference (not an installer)

[Host-operations PR1](https://github.com/arcforgelabs/openclaw-host-operations/pull/1)
retains the only recorded September session-restore/merge example at commit
`d5e9102f3b64527e4ef24c8044a7cfcbe50e5901`:

- [`bin/openclaw-session-restore`](https://github.com/arcforgelabs/openclaw-host-operations/blob/d5e9102f3b64527e4ef24c8044a7cfcbe50e5901/bin/openclaw-session-restore)
- [`bin/openclaw-session-restore-merge.py`](https://github.com/arcforgelabs/openclaw-host-operations/blob/d5e9102f3b64527e4ef24c8044a7cfcbe50e5901/bin/openclaw-session-restore-merge.py)

They hard-code the September incident database and agent `arc`. Keep the PR ref
and its private evidence reachable before archival. Do not install these scripts
or merge them into a general restore tool. The old README says snapshots precede
the stop by about ten minutes: its automatic database rollback is not loss-free.
Preserve the fail-closed lesson (restore must exist before live files move) without
reviving its automatic rewind.

## Provenance

Adapted selectively from `openclaw-deploy` at
`1dcbb948d15a8fab463b77fe67110f4d4eb947cb`, `support/managed-updates.md` and
`support/plugin-changes.md`, and `openclaw-host-operations` at
`aeefab332aada6302814ba6f1e96e479f22f3bbf`, `README.md`. Historical incident
registers and private artifacts remain at their original private sources.
