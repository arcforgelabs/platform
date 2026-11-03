# Vendor parent keys

A parent key is a vendor key that mints per-stack keys (platform#244). Only
a vendor console can make a parent, so it is one of the few items that stay
readable, and only behind a YubiKey tap (design amendment on #193).

`.sops.yaml` encrypts every file here to the three YubiKey recipients only.
The gateway has no recipient: it gets the plain value on SSH stdin for one
mint run, in memory, and keeps no copy. The Linode path below feeds step 4.3
of [arcforgelabs/platform#221](https://github.com/arcforgelabs/platform/issues/221).

| File | Key | Made by | Used by |
|---|---|---|---|
| `linode.sops.yaml` (made 27 Oct 2026, expires about 27 Apr 2027) | `linode_parent_token` | Samuel in the Linode console: Account read/write, Linodes read/write, Firewalls read/write, Volumes read/write, Events read only, 6 months. Stored with `scripts/linode/with-parent store` | `scripts/linode/with-parent run …` to `linode-mint-token` on the gateway |

Before step 4.3, child keys go straight into gateway environment files.
They never live in this folder.

## Linode parent path into OpenBao

This section owns the Linode parent access contract for
[arcforgelabs/platform#244](https://github.com/arcforgelabs/platform/issues/244).
The OpenBao thread owns this work, within step 4.3. This is a proposed path, not a live change.

Draft [arcforgelabs/platform#460](https://github.com/arcforgelabs/platform/pull/460) owns the
[remint path list](https://github.com/arcforgelabs/platform/blob/cursor/openbao-remint-221-d267/docs/secrets/remint-paths.toml)
and the [remint playbook](https://github.com/arcforgelabs/platform/blob/cursor/openbao-remint-221-d267/docs/secrets/remint-playbook.md).
Use their batch order and cutover gates. This parent path feeds their `4-before-linode-children` entry.

| Item | Contract at step 4.3 |
|---|---|
| Register row | `linode-parent` in [register.toml](../../docs/secrets/register.toml) owns the location, scopes and dates. |
| OpenBao mount | Version-2 key/value mount `kv-admin/`, outside the gateway's broad `secret/*` access. |
| Logical path and field | `kv-admin/linode/parent`, field `token`, as proposed in the remint path list. |
| Read and write path | `kv-admin/data/linode/parent`. |
| Metadata path | `kv-admin/metadata/linode/parent`, with `custom_metadata.register_id = "linode-parent"`. |
| Writer | The approved parent rotation job on `prod-forge-gateway`. Samuel creates the parent in the Linode console. |
| Reader | The Linode mint job on `prod-forge-gateway`, through its own short-lived OpenBao token after YubiKey approval. |
| Parent scopes | `account:read_write`, `linodes:read_write`, `firewall:read_write`, `volumes:read_write`, `events:read_only`. |
| Parent expiry | Six months. Confirm the provider date and record the next rotation date before use. |

The [design amendment](https://github.com/arcforgelabs/platform/issues/193#issuecomment-6433079376)
permits a readable vendor parent only after a YubiKey tap.
Require a control-group approval for each mint run. A gateway certificate alone must not permit a parent read.
Keep routine runner and customer identities outside this path. Keep parent writes separate from the mint job's read access.

The approved reader sends only the `token` field into the standard input of
[`scripts/linode/mint-token`](../../scripts/linode/mint-token), installed as `/usr/local/sbin/linode-mint-token`.
The parent stays in memory and pipes for that run. Never put it in arguments, logs, or an environment file.
End the job's OpenBao token after the run, including on failure.
Set the token duration in the reviewed role before live use.

OpenBao's [key/value engine does not issue leases](https://openbao.org/docs/concepts/lease/).
The short lease in the design means temporary OpenBao read access.
Its end does not expire or revoke the Linode parent or its children.
Provider expiry and provider revocation remain separate gates in the remint playbook.
See the [version-2 path rules](https://openbao.org/docs/secrets/kv/kv-v2/#acl-rules) for the data and metadata paths.

## Gates before this path can serve a mint run

These gates remain open. This documentation does not supply the mount, role, policy, approval flow, or parent delivery code.

- [ ] Require the step-4.2 sign-in and approval proof from the step-4.3 playbook.
- [ ] Configure the reviewed mount, separate writer, and guarded reader through the OpenBao owner.
- [ ] Prove that no approval, a wrong identity, and an expired OpenBao token each prevent a parent read.
- [ ] Prove an approved read reaches the existing mint script without a value in output or a persistent file.
- [ ] Require the register reference before any mint. Resolve the metadata rule recorded in the remint playbook before live use.
- [ ] Replace the current parent through the approved console rotation job, straight into OpenBao. Do not import the old value.

The current [`with-parent`](../../scripts/linode/with-parent) reads the encrypted file and sends the parent through Secure Shell standard input.
The current mint script writes children to gateway files. Neither script reads or writes OpenBao.
Their OpenBao delivery and refusal checks need a code change under step 4.3 before this path can pass.
Use that integration with the existing mint script. Do not add an interim encrypted parent or a separate mint track.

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

Treat `platform-parent-20261027` separately from the seven children.
Its provider revoke and the removal of its encrypted copy each need Samuel's named go and a Deploy record.
Require the new parent access proof and all affected consumer gates before either action.
Until provider revoke, use the playbook's approved way back. After revoke, an old encrypted copy cannot restore a key.

This documentation grants no permission to mint, revoke, apply, delete, or change a live service.
