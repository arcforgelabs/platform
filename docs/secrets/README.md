# Secret register

`register.toml` is the one record of every long-lived secret on the platform: who owns it, where it lives, its scope, its expiry and its next rotation date. It holds names and dates only.

## What OpenBao does, and what this file does

The two do not overlap. Each fact has one home.

| Job | Home |
|---|---|
| The secret value | OpenBao (from step 4.3), or SOPS until then. Never this file. |
| Who may read a value, and the audit log of each read | OpenBao |
| Short-lived secrets: agent tokens, support certificates, leases | OpenBao makes and expires them. No row here. |
| Keys that expire within one day by design (join keys, App install tokens) | The code that mints them. No row here. |
| Owner, scope, expiry and rotation date of each long-lived key, wherever it lives | This file |

OpenBao has no engine that makes Linode, Cloudflare, Tailscale, Grafana, Vultr or GitHub keys. It holds the vendor parent keys, and our mint scripts or a person make the rest. Some keys never sit in OpenBao at all: the YubiKey age keys, the Artificial Analysis proxy key and the review bot tokens. So the dates live here, for every key. A row may name its `openbao_path`; OpenBao does not copy the row.

The [Linode parent access contract](../../secrets/vendor-parents/README.md#linode-parent-path-into-openbao)
feeds the Secrets Manager retirement step.
The remint work owns the remint paths and revoke checklist.

## Rules

- A new long-lived key adds its row in the same pull request that first uses it.
- Keys minted by code must expire or be scheduled for rotation within 92 days of `made`. Other kinds have 366 days. If the real expiry is later, record it in `expires` and set `rotate_by` within that limit.
- A vendor with no expiry: `expires = "none"`, a `rotate_by` date and a `no_expiry_reason`.
- An expiry that nobody has read yet: `expires = "unknown"` and a `check_by` date.
- No value, key id, fingerprint or address. The check fails on IPv4 and IPv6 addresses, Tailscale client ids, fingerprints and long hex strings. The required `secret-scan` check also runs on every pull request.
- For a retirement review explicitly deferred without a deadline, keep `state = "retire"` and record the decision in `retirement_deferred`. Keep the linked cleanup issue open. Dated rows still publish their next date.
- When a key is rotated, the same pull request changes `made` and the dates. When a key is removed, the row goes.

## Alerts

Grafana sends the reminders (Samuel's choice, 12 Nov 2026). The daily GitHub job is gone (#967).

1. Each gateway-runner role run copies this file and `scripts/secrets/expiry-watch` to prod-forge-gateway, at the role run's commit. A merge alone changes nothing on the gateway: a changed row reaches Grafana only after the next role run.
2. At UTC midnight and after a timer restart, `platform-secret-register.timer` runs `expiry-watch --textfile`. It writes `/var/lib/arcforge/metrics/secret_register.prom`, the Alloy text file folder. The service runs as a dynamic user in the group `alloy`, with no capability and no network. It cannot see `/etc/arcforge/secrets` or the tofu state keys.
3. Alloy sends one series per dated live or retire row: `arcforge_secret_next_date_timestamp_seconds`, the Unix time of the row's next date (`expires`, `rotate_by`, `check_by` or `retire_by`) at 00:00 UTC. The exporter selects the earliest date until a recorded expiry passes, then publishes that expiry even if a maintenance deadline was earlier. The labels are `id`, `vendor`, `owner`, `kind`, `state`, `why` (the date field) and `date`. No title, note, scope or `lives` text leaves the gateway. Alloy also sends `arcforge_secret_register_rows` and `arcforge_secret_register_last_run_timestamp_seconds`.
4. Grafana (`tofu/grafana/secrets.tf`, folder `arcforge-security`) sends:

| Rule | Severity | Fires when |
|---|---|---|
| Key due within 30 days | warning: email once a day, no page | A row's next date is 30 days away or less |
| Key past its date | Critical pager for `expires`; daily warning email for other date fields | The reported date has come (00:00 UTC on that date) |
| Key register not read | high | No complete read for 2 days, or the gateway's Alloy reports and no register series exists |

Expiry dates cross at 00:00 UTC. The next register refresh, Alloy scrape and
five-minute Grafana pending period can delay the page by several minutes.

A register with a problem (`--check` fails) writes nothing. The old file stays, and "Key register not read" fires 2 days later. So keep `--check` green: it runs in CI.

The alert closes when the row has a new date and a role run has copied it. The reminder stays active until that change reaches Grafana. Recorded expiry dates come from the register and are evaluated without calling the credential provider. Existing IRM groups need acknowledgement and manual closure; the severity change does not close them. To stop a reminder: do the work, change the row in a pull request, then run the role (`sudo -n platform-role-self <merge commit>`) with a journal.

Run it by hand:

```sh
python3 -I scripts/secrets/expiry-watch --check
python3 -I scripts/secrets/expiry-watch --dry-run
python3 -I scripts/secrets/expiry-watch --textfile /tmp/secret_register.prom
python3 -I scripts/secrets/test-expiry-watch
```

`--dry-run` prints each reminder that is due within 30 days. With no mode, the script opens a `Secret due` GitHub issue for each, with `gh`. No schedule runs that mode now. Run that mode only when Samuel asks. Agents use `--check`, `--dry-run` or `--textfile`.

`owner` and `vendor` are also Grafana labels. `--check` accepts only short names in them: letters, digits, space and `, . ( ) / + -`, at most 80 characters.

## Rotation

Cloudflare child tokens rotate in batches (#629). When a "Key due within 30 days" alert names Cloudflare stack tokens, an agent opens a journal, runs `mint-token rotate` on the gateway with [`cloudflare-rotation.toml`](cloudflare-rotation.toml), and Samuel gives one staff-approve approval for the whole batch. The run finds each token in the gateway env files, mints it again with the same scope and a 90-day expiry, proves it, swaps its lines and deletes the old one. The agent then updates `made` and `expires` here in a pull request. Its `unmapped` list shows live `platform-` tokens that sit in no env file and have no skip entry with a reason.

Not automated yet: Linode children (wait for the Linode parent in OpenBao, #244), keys that also sit in SOPS or tofu state, and keys that only a console makes.

## Later

After step 4.3, a read-only job on the gateway lists the live keys at each vendor (`mint-token list`, `linode-mint-token list`). A live key with no row is a finding, sent to Grafana Cloud, which opens a GitHub issue. That job keeps this file complete. It is not built yet.
