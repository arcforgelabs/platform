# Secret register

`register.toml` is the one record of every long-lived secret on the platform: who owns it, where it lives, its scope, its expiry and its next rotation date. It holds names and dates only. Issue: platform#298.

## What OpenBao does, and what this file does

The two do not overlap. Each fact has one home.

| Job | Home |
|---|---|
| The secret value | OpenBao (from step 4.3), or SOPS until then. Never this file. |
| Who may read a value, and the audit log of each read | OpenBao |
| Short-lived secrets: agent tokens, support certificates, leases | OpenBao makes and expires them. No row here. |
| Keys that expire within one day by design (join keys, App install tokens) | The code that mints them. No row here. |
| Owner, scope, expiry and rotation date of each long-lived key, wherever it lives | This file |
| A warning before a key expires or is due for rotation | `.github/workflows/secret-expiry.yml`, from this file |

OpenBao has no engine that makes Linode, Cloudflare, Tailscale, Grafana, Vultr or GitHub keys. It holds the vendor parent keys, and our mint scripts or a person make the rest. Some keys never sit in OpenBao at all: the YubiKey age keys, the Artificial Analysis proxy key and the review bot tokens. So the dates live here, for every key. A row may name its `openbao_path`; OpenBao does not copy the row.

The [Linode parent access contract](../../secrets/vendor-parents/README.md#linode-parent-path-into-openbao)
feeds [arcforgelabs/platform#221](https://github.com/arcforgelabs/platform/issues/221), step 4.3.
It links to draft [arcforgelabs/platform#460](https://github.com/arcforgelabs/platform/pull/460), which owns the remint paths and revoke checklist.

## Rules

- A new long-lived key adds its row in the same pull request that first uses it.
- Keys minted by code: an expiry or rotation date at most 92 days after `made`. Other kinds: at most 366 days.
- A vendor with no expiry: `expires = "none"`, a `rotate_by` date and a `no_expiry_reason`.
- An expiry that nobody has read yet: `expires = "unknown"` and a `check_by` date.
- No value, key id, fingerprint or address. The check fails on IPv4 and IPv6 addresses, Tailscale client ids, fingerprints and long hex strings. The required `secret-scan` check also runs on every pull request.
- When a key is rotated, the same pull request changes `made` and the dates. When a key is removed, the row goes.

## Alerts

Every day at 07:47 Adelaide time, `scripts/secrets/expiry-watch` reads the file. For each row whose next date (`expires`, `rotate_by`, `check_by` or `retire_by`) is 30 days away or less, it opens one issue titled `Secret due: <title>`, assigned to `assignee`. It adds a comment only when the date or the overdue state changes.

Run it by hand:

```sh
python3 -I scripts/secrets/expiry-watch --check
python3 -I scripts/secrets/expiry-watch --dry-run
python3 -I scripts/secrets/test-expiry-watch
```

## Rotation

Cloudflare child tokens rotate in batches (#629). When a `Secret due` issue names Cloudflare stack tokens, an agent opens a Deploy record, runs `mint-token rotate` on the gateway with [`cloudflare-rotation.toml`](cloudflare-rotation.toml), and Samuel gives one staff-approve approval for the whole batch. The run finds each token in the gateway env files, mints it again with the same scope and a 90-day expiry, proves it, swaps its lines and deletes the old one. The agent then updates `made` and `expires` here in a pull request. Its `unmapped` list shows live `platform-` tokens that sit in no env file and have no skip entry with a reason.

Not automated yet: Linode children (wait for the Linode parent in OpenBao, #244), keys that also sit in SOPS or tofu state, and keys that only a console makes.

## Later

Step 4.3 has an [offline remint playbook](remint-playbook.md) and one
[proposed path list](remint-paths.toml) (arcforgelabs/platform#221).
The path list also holds proposed register rows. Move them here after the
arcforgelabs/platform#219 change merges, or in a follow-up. They are not active rows.

After step 4.3, a read-only job on the gateway lists the live keys at each vendor (`mint-token list`, `linode-mint-token list`). A live key with no row is a finding, sent to Grafana Cloud, which opens a GitHub issue. That job keeps this file complete. It is not built yet.
