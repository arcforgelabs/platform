# Console PostgreSQL backup monitoring · offline replacement

**Hold production.** This package replaces the gateway-side observation logic only. The Console Worker still creates the encrypted copy. No live broker, production permission, schedule, alert change or restore is included.

## Why this job

The daily monitor has bounded inputs and three timestamps that can be compared offline. It can be separated from order processing if its access is narrowed. It currently shares the order runner token. Do not move that credential. The replacement has no HTTP client, backup decryption key, privileged database identity or general job permission.

Source baseline [ee43e2ab](https://github.com/arcforgelabs/platform/commit/ee43e2ab4920f7ff3006fd197c99a60a22e2a706) on 21 Dec 2026. [Console configuration](https://github.com/arcforgelabs/platform/blob/ee43e2ab4920f7ff3006fd197c99a60a22e2a706/tofu/console/backups.tf#L23-L35) and [alert configuration](https://github.com/arcforgelabs/platform/blob/ee43e2ab4920f7ff3006fd197c99a60a22e2a706/tofu/grafana/console-backups.tf) default the nightly copy and the no-data activation flag to false. The [existing schedule](https://github.com/arcforgelabs/platform/blob/ee43e2ab4920f7ff3006fd197c99a60a22e2a706/ansible/roles/gateway-runner/files/platform-console-pg-watch.timer) targets 17:30 UTC plus up to ten minutes after the 16:30 copy. These are source observations. The installed state remains unknown. If the copy is intentionally disabled, leave it disabled. Confirm whether the owner wants a dormant replacement before scheduling anything.

## Source and candidate behavior

- [Current watcher](https://github.com/arcforgelabs/platform/blob/ee43e2ab4920f7ff3006fd197c99a60a22e2a706/ansible/roles/gateway-runner/files/platform-console#L280-L331) publishes the latest upload before calling the restore test. The candidate preserves that sequence and the previous successful test timestamp. It uses a separate locked directory and atomic replacement. A valid empty list sets the newest timestamp to zero. An unavailable or invalid listing never advances any timestamp.
- [Worker listing](https://github.com/arcforgelabs/platform/blob/ee43e2ab4920f7ff3006fd197c99a60a22e2a706/ui/worker/pg/backup.ts#L284-L317) returns up to seven entries ordered by object name. The candidate chooses the maximum upload timestamp among these entries, breaking ties by object name. The old test asks for an unspecified latest copy. To avoid testing a different generation when a copy arrives mid-run, the candidate names the selected object and requires the response to match. The name hash identifies the reference only. It does not authenticate the contents.
- [Worker restore check](https://github.com/arcforgelabs/platform/blob/ee43e2ab4920f7ff3006fd197c99a60a22e2a706/ui/worker/runner.ts#L1178-L1215) with write false uses the system scope. [Temporary-table comparison](https://github.com/arcforgelabs/platform/blob/ee43e2ab4920f7ff3006fd197c99a60a22e2a706/ui/worker/pg/backup.ts#L426-L474) checks counts and checksums, then rolls back. This still consumes real database resources. The candidate refuses writable responses, mismatches, inconsistent totals, missing tables and duplicated table names. A later schema may add empty tables. A successful result relies on the Worker's checks and does not prove independent disaster recovery.
- One local pass uses two Unix socket requests at most. The service never selects a live URL. It emits only the isolated metric prefix and a short receipt with timestamps, outcome and a reference digest when available. An absent socket, disabled listing, timeout or failed check returns nonzero. No automatic retry is configured. An unexpected error after the first publish leaves the newest upload visible and preserves the prior successful restore.

## Offline verification

From the Platform repository root with Linux and Python 3.11 or newer, use the fixture suite below. The integration comparison loads the gateway script with a fake caller. No systemd service is started.

```sh
python3 -IB scripts/console-backup-shadow/test_observer.py -v
python3 -IB ansible/roles/gateway-runner/tests/test-platform-console.py BackupJobs
systemd-analyze verify scripts/console-backup-shadow/arcforge-console-shadow.{service,timer}
```

The offline cases cover exact copy selection, refusal of write mode, late schema additions, downtime, false success, invalid payloads, overlap, atomic write failure, restart, time boundaries and original timestamp parity. Never provide real backup records to the test suite.

## Missing production boundary

The list reports counts only. The Worker must verify table identities and checksums against the original dump. Later schema additions can contribute empty tables only. A matching row total alone cannot establish a successful check.

A future authorized owner must provide an independently authenticated inspection service. The socket contract is one JSON request and one JSON response per connection, with EOF framing and a 512 KiB reply cap. Only a root-owned socket in a root-owned directory without group or other write access at `/run/arcforge-console-check/inspect.sock` is admitted. Use a dedicated non-login account with socket access restricted to its group. Authenticate the caller at the server and deny all other methods and fields. The client validates replies. The broker must independently enforce these permissions.

| Local request | Required owner behavior |
|---|---|
| `{"op":"list"}` | Return the exact backup list schema from the [runner route](https://github.com/arcforgelabs/platform/blob/ee43e2ab4920f7ff3006fd197c99a60a22e2a706/ui/worker/runner.ts#L283-L293), with no row data. Return `{"status":"unavailable"}` for an unavailable listing. Distinguish intentional disablement and unexpected 404s in owner evidence. |
| `{"op":"test","object":"<listed copy>","write":false}` | Admit one fresh, previously listed object, require a read-only test and return the Worker result only. No real restore, admin pool, arbitrary paths or forwarded user parameters. Bind each reply to the current request. Require independent expiry, replay controls, concurrency limit, audit and bounded timeouts. |

A proxy holding the existing broad runner credential would preserve the shared dependency. Require separate workload authorization before connecting the monitor. Demonstrate denial of order, billing, backup mutation, unknown object, stale object and restore-write requests. The simulated broker only validates the client contract. Do not deploy a fixture as a broker.

## Future verification and rollback

1. **Baseline.** Console and Infrastructure reliability must confirm whether the copy and no-data alerts are active. Obtain the effective schedule, last copy and restore evidence, version, permitted database load and current owner. Coordinate with Gateway 1 before any dependency on the live host. Keep the writer pilot separate.
2. **Prepare.** Review the broker, target host and independent monitoring route in a separate change. Use a private read-only release under `/opt/arcforge-console-shadow/current`. Give Alloy read-only access to the service's dedicated state directory. Require managed collection, a service restart, repeat host configuration and separate evidence retention. Do not place samples in the existing gateway metrics directory.
3. **Compare without a duplicate restore.** Start with approved replayed, sanitized responses in isolation. For any later live comparison, have one authorized owner emit evidence of one test. Do not run both schedulers against the database. If one observation cannot serve both, stop and request a separately scoped test window. Confirm clock, backup reference, table totals, activation state and freshness after an overnight cycle and restart.
4. **Verify alerts.** Use only `arcforge_console_shadow_` series scoped to the approved host. Test age strictly greater than 93600 seconds for `backup_newest_timestamp_seconds`, and greater than 180000 seconds for `restore_test_last_success_timestamp_seconds` and `watch_last_run_timestamp_seconds`. Test missing telemetry separately when monitoring is active. A zero timestamp means no evidence. `restore_passed` is zero while pending or failed. Check service exit and receipt to distinguish the two. Verify exactly one test notification per condition. The existing alert selectors must remain unchanged during shadowing.
5. **Abort.** Hold on missing authority, broad token dependence, double invocation, unexpected writes, stale or ambiguous evidence, table mismatch, missing metrics, increased load or customer impact. Stop candidate admission and reconcile any call already in flight. Never retry an uncertain call just to obtain a receipt. Preserve the protected baseline, receipts and last good state. No data rollback is part of this monitor change.
6. **Hand back.** During offline preparation there is nothing to reverse on the gateway. During an approved shadow, isolate only the candidate schedule and collector. Confirm the original job and alerts remain healthy. If a later transfer fails, first confirm no pending duplicate, restore the previous verified identity and schedule under Gateway 1 coordination, verify a fresh successful cycle and then switch notification routing back. Keep stale alarms visible if neither source is healthy. No deletion or credential retirement.

**Acceptance** requires a denied write and cross-job attempt, one matched temporary-table test, confirmed rollback at the database boundary, no duplicate calls, matching freshness evidence across restart, tested alert delivery and an independently observed handback. None of these live results is claimed here.
