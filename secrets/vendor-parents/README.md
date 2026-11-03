# Vendor parent keys

A parent key is a vendor key that mints per-stack keys (platform#244). Only
a vendor console can make a parent, so it is one of the few items that stay
readable, and only behind a YubiKey tap (design amendment on #193).

No parent file lives here now. The Linode parent moved into OpenBao at step
4.3 of [arcforgelabs/platform#221](https://github.com/arcforgelabs/platform/issues/221)
(Deploy #669, 3 Nov 2026), and the old SOPS copy was removed after its
provider revoke. `.sops.yaml` keeps the YubiKey-only rule for this folder in
case a future vendor parent cannot go to OpenBao.

| Parent | Where | Made by | Used by |
|---|---|---|---|
| Linode `platform-parent-20261103` (6 months) | OpenBao `kv-admin/linode/parent`, field `token` | Samuel in the Linode console: Account, Linodes, Firewalls and Volumes read/write, Events read only. Put with `scripts/openbao/put-parent.sh linode/parent` | `linode-mint-token` on the gateway, one staff-approve approval per run (one sign-in can approve a batch, #690) |

## Linode parent path into OpenBao

This section owns the Linode parent access contract for
[arcforgelabs/platform#244](https://github.com/arcforgelabs/platform/issues/244).
The OpenBao thread owns this work, within step 4.3. The path is live (Deploy #669).

Draft [arcforgelabs/platform#460](https://github.com/arcforgelabs/platform/pull/460) owns the
[remint path list](https://github.com/arcforgelabs/platform/blob/cursor/openbao-remint-221-d267/docs/secrets/remint-paths.toml)
and the [remint playbook](https://github.com/arcforgelabs/platform/blob/cursor/openbao-remint-221-d267/docs/secrets/remint-playbook.md).
Use their batch order and cutover gates. This parent path feeds their `4-before-linode-children` entry.

| Item | Contract at step 4.3 |
|---|---|
| Register row | `linode-parent` in [register.toml](../../docs/secrets/register.toml) owns the location, scopes and dates. |
| OpenBao mount | Version-2 key/value mount `kv-admin/`, outside the gateway's broad `secret/*` access. |
| Logical path and field | `kv-admin/linode/parent`, field `token`. |
| Read and write path | `kv-admin/data/linode/parent`. |
| Metadata path | `kv-admin/metadata/linode/parent`. `put-parent.sh` sets no `custom_metadata` yet; the register row is the link. |
| Writer | Samuel (group staff-write) with `scripts/openbao/put-parent.sh linode/parent` on workstation-01, after he makes the parent in the Linode console. Staff cannot read it back. |
| Reader | `linode-mint-token` on `prod-forge-gateway`: gateway certificate sign-in, then a wrapped read held by a control group until one staff-approve approval (`scripts/openbao/staff-approve.sh`). |
| Parent scopes | `account:read_write`, `linodes:read_write`, `firewall:read_write`, `volumes:read_write`, `events:read_only`. |
| Parent expiry | Six months. Confirm the provider date and record the next rotation date before use. |

The [design amendment](https://github.com/arcforgelabs/platform/issues/193#issuecomment-6433079376)
permits a readable vendor parent only after a YubiKey tap.
Require a control-group approval for each mint run. A gateway certificate alone must not permit a parent read.
Keep routine runner and customer identities outside this path. Keep parent writes separate from the mint job's read access.

[`scripts/linode/mint-token`](../../scripts/linode/mint-token), installed as `/usr/local/sbin/linode-mint-token`,
uses the Cloudflare mint's `master_from_openbao` for the read (one owner).
The parent stays in memory and pipes for that run, never in arguments, logs, or an environment file.
The wrapping token and the gateway token are revoked after the read, including on failure.

OpenBao's [key/value engine does not issue leases](https://openbao.org/docs/concepts/lease/).
The short lease in the design means temporary OpenBao read access.
Its end does not expire or revoke the Linode parent or its children.
Provider expiry and provider revocation remain separate gates in the remint playbook.
See the [version-2 path rules](https://openbao.org/docs/secrets/kv/kv-v2/#acl-rules) for the data and metadata paths.

## Proof (Deploy #669)

- `scripts/openbao/test-staff.py`: no approval gives no parent; an approval by staff-write alone does not count; one staff-approve approval gives one read.
- Live, 3 Nov 2026: one approved `linode-mint-token list` read the new parent and listed the account's tokens; one approved `revoke platform-parent-20261027` removed the old parent (id 74903698).

## Seven hand-made children and the old parent

The [Linode read pass](https://github.com/arcforgelabs/platform/issues/231#issuecomment-6439441503)
records seven hand-made children and one parent. It is historical evidence, not a current provider inventory.
The register groups six children in `linode-stack-tokens`; `linode-wazuh-audit` records the seventh.

The [Linode checklist in the remint playbook](https://github.com/arcforgelabs/platform/blob/cursor/openbao-remint-221-d267/docs/secrets/remint-playbook.md#linode-parent-and-seven-old-tokens)
owns all seven labels, their consumer gates, and each revoke record.
Recheck the live labels, scopes, expiry dates, and every consumer before the approved batch.
Keep the old register rows until their last provider revoke has evidence.
Record replacement locations, dates, and code-mint status in the cutover change.
Code-minted children need an expiry or rotation date within 92 days, per the register rules.

The old parent `platform-parent-20261027` was revoked at Linode on 3 Nov 2026
with Samuel's named go (Deploy #669), and its encrypted copy was removed.

This documentation grants no permission to mint, revoke, apply, delete, or change a live service.
