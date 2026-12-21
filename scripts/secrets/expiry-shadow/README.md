# Independent expiry reporter

This is an uninstalled candidate. Nothing in inventory, CI, gateway tools, Grafana or the writer pilot enables it. The only intended output is a separate Prometheus textfile plus a short journal receipt. Keep the existing alerts and timer authoritative during comparison.

## Build and test offline

From the Platform root on Linux with Python 3.11+, Git, Bubblewrap and systemd-analyze, run the following. The test makes a temporary local commit with synthetic authorship and no remote. Require the isolated entry test to run. It checks the unit definitions, then runs the command in a sandbox with no network. It does not start systemd services.

```sh
python3 -IB scripts/secrets/expiry-shadow/test_shadow.py -v
python3 -IB scripts/secrets/test-expiry-watch
python3 -IB ansible/roles/gateway-runner/tests/test-platform-secret-register.py
```

After review and CI, the release owner can build a **new, empty destination** from one full local commit containing these files. The builder refuses an existing destination. Use a private build directory. Discard failed partial builds. The source argument identifies the code and register together. Pin both for each refresh. Never feed it a floating branch.

```sh
python3 -IB scripts/secrets/expiry-shadow/build.py "$REVIEWED_COMMIT" "$NEW_RELEASE_DIR"
```

The manifest detects drift. It does not authenticate the release. An independent owner must verify the commit, CI, installed file digests and expected register version against the approved release before activation. Never run a writable candidate as root.

## Deployment contract for a separately approved window

1. Choose a non-gateway Linux host with the normal base Alloy configuration, reliable UTC and no production writer duties. Check series budget before ingestion. No provider, OpenBao, GitHub or customer credential belongs in this job.
2. Use a dedicated non-login static account and group named arcforge-expiry. The private build directory is mode 0700. Install a separate immutable root-owned release readable by that account, directories 0750 and files 0640, group arcforge-expiry. Protect its parents and the current symlink under /opt/arcforge-expiry. Only the approved installer can switch it. Install reviewed units separately as root-owned 0644. Systemd creates the private state directory. Give Alloy read and traverse access only, for example with a read-only ACL for its service identity. Validate access to the renamed file after each refresh and denial of writes by Alloy. The reporter must have no write access to shared metrics or release files.
3. The optional collector fragment needs owner-managed inclusion for that host in ansible/roles/security-agent/tasks/alloy.yml. That role removes unlisted files. An unmanaged copy will disappear. Require a supported Alloy version, config validation, host label, common relabel receiver, permissions after restart and a second role run. Verify scrape limits including exporter overhead. Keep the new prefix out of existing rules. The isolated reporter caps deadline rows at 240, plus four gauges. Do not raise the cap without checking costs.
4. Use the separately expected release_info labels to detect stale code and register copies even when a timer is healthy. The base journal filter omits this service. Retain the release receipt independently with UTC, approved commit, input hashes, sample counts, scrape result and alert evidence. Keep register metadata internal. Never send raw register files to monitoring.

## Candidate queries for the monitoring owner

These are review templates. Substitute the single approved host and independently verified digests. No recording rule or alert is installed here. Use the existing security folder routing only after dedicated review. Collect and compare silently first.

**Deadlines** — use this expression as the replacement for secret_left in tofu/grafana/secrets.tf. Keep the existing thresholds, labels, annotations, five-minute hold and severity rules. Upcoming means strictly positive and at most 2592000 seconds. An elapsed expiry is critical. Other overdue maintenance is a warning.

```promql
max by (id,vendor,owner,kind,state,why,date) (
  arcforge_expiry_shadow_next_date_timestamp_seconds{collector="alloy",host="HOST"}
) - time()
```

**Freshness** — alert on a positive result for one hour. This also detects absence without borrowing the old host heartbeat.

```promql
(time() - max(arcforge_expiry_shadow_register_last_run_timestamp_seconds{collector="alloy",host="HOST"}) > bool 172800) or vector(1)
```

**Release and completeness** — require each expression to return one. Alert on zero or missing data. Also compare expected register_rows and deadline_rows to the release receipt. A newly approved register requires a reviewed rollout and expected-digest update. A new commit alone never switches the reader.

```promql
(
  (count(arcforge_expiry_shadow_release_info{collector="alloy",host="HOST"}) == bool 1)
  * (count(arcforge_expiry_shadow_release_info{collector="alloy",host="HOST",source="COMMIT",reader_sha256="READER",register_sha256="REGISTER"}) == bool 1)
) or vector(0)
```

```promql
(count(arcforge_expiry_shadow_next_date_timestamp_seconds{collector="alloy",host="HOST"}) == bool max(arcforge_expiry_shadow_deadline_rows{collector="alloy",host="HOST"})) or vector(0)
```

## Verification and rollback

- Compare identical releases at the same UTC boundary. Normalize the metric prefix only. Check each deadline, label and date, expected counts, activation, midnight plus jitter, missed schedule, restart and repeat role application. Test absent collector, stale and wrong release, interrupted write, past expiry and upcoming warning. Confirm one delivery through a test destination and no duplicates. Preserve the prior release, alert rules, schedule and installation record.
- Stop on mismatch, budget pressure, absent samples, stale receipt, missed or duplicate alert. During shadowing, isolate only the candidate collector and schedule under the approved rollback. Verify the original reader and notifications remain healthy. A disabled timer leaves the last file in place, so check that the collector no longer exports stale samples.
- If a future handoff fails, first prove the old source is current and readable, restore its approved schedule if needed and check fresh samples. Switch the authoritative rules back as one reviewed change, verify delivery, then isolate the successor. Keep stale alarms visible if neither source can be proved. Retain receipts and state. Host selection, production installation, cutover and eventual withdrawal each remain outside this package.
