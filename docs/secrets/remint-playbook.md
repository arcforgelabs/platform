# Step 4.3: mint new keys into OpenBao

This change is offline preparation. It grants no permission for a live change.
Do not mint, revoke, apply, disable Secrets Manager, or use gateway root under this change.

Owner: [arcforgelabs/platform#221](https://github.com/arcforgelabs/platform/issues/221).
Order: [arcforgelabs/platform#215](https://github.com/arcforgelabs/platform/issues/215), step 4.3.
Design: [arcforgelabs/platform#193](https://github.com/arcforgelabs/platform/issues/193).

## Before a live batch

1. Read the latest step records. Do not treat this document as proof of the live state.
2. Require the core gate and recovery drill from [arcforgelabs/platform#219](https://github.com/arcforgelabs/platform/issues/219).
3. Require staff sign-in and control-group proof from [arcforgelabs/platform#220](https://github.com/arcforgelabs/platform/issues/220).
4. Require Samuel's typed go for the named batch.
5. Open a [Deploy record](../tracking.md#deploys) with the commit, paths, consumers, old labels, and way back.
6. Resolve each template in [remint-paths.toml](remint-paths.toml) to its real path and register row.
7. Merge the proposed register rows before a mint uses them.
8. Check each consumer's final OpenBao delivery path before a mint starts.

Stop if a gate fails, a consumer has no OpenBao reader, or a register row is missing.
Stop if a template, field, scope, expiry, role, or old label is not clear.
Stop if a job can read a parent without the required YubiKey approval.
Never print a value. Send values through a pipe or a protected job environment.
Run privileged provider changes only through repository tools on prod-forge-gateway.

## Path and register ownership

[remint-paths.toml](remint-paths.toml) owns the proposed paths, fields, writers, readers, and mint order.
It also holds proposed `[[secret]]` rows for new register ids.
[register.toml](register.toml) stays the owner of long-lived key records and dates.
Move those rows into it after the arcforgelabs/platform#219 pull request merges, or in a follow-up.
Update existing rows' paths, key classes, locations, and dates in that follow-up too.
Keep a retired row until its last old key is revoked.
Do not use the proposed rows as a second active register.

Each concrete path must carry `custom_metadata.register_id` equal to its register row's `id`.
For a grouped register row, each concrete path carries the same group id.
Replace `<name>`, `<stack>`, `<service>`, and `<job>` before use.
For customer templates, expand the id and the register row together. Use synthetic names in review evidence.
Set `expires_at` on long-lived Cloudflare runtime children.
Keep owner and date facts in the register; metadata holds a reference only.

The brief requires this reference and a mint refusal when the reference is missing.
The [arcforgelabs/platform#221 comment](https://github.com/arcforgelabs/platform/issues/221#issuecomment-6435580469) requires it too.
A [later arcforgelabs/platform#298 comment](https://github.com/arcforgelabs/platform/issues/298#issuecomment-6435999546) dropped it.
This proposal follows the brief. Resolve that recorded difference before live use.
Future mint jobs must check the path list and register before they request a parent or make a child.
This change adds no mint integration. That check and its refusal proof remain a live-use prerequisite.

## Mint order

| Step | Batch | Required result |
|---|---|---|
| 1 | Customer Keycloak | Deferred to step 5.1. Its first secrets go straight into OpenBao. |
| 2 | Cloudflare master | A new master at `kv-admin/cloudflare/master`; one guarded read per batch. |
| 3 | `tailscale-policy-read` | A new policy-read client in OpenBao; the export tool uses it. |
| 4 | Recorded phase-2 keys | New parents and children at the paths in the path list; each consumer proves its read. |
| 5 | Bitwarden retirement | Delete approved copies first. Disable Secrets Manager only after the final checks. |

Samuel reversed the interim SOPS plan for steps 5.1 and 5.2.
See the [arcforgelabs/platform#221 correction](https://github.com/arcforgelabs/platform/issues/221#issuecomment-6441292130).
There are no interim customer Keycloak or customer Gateway secrets to remint now.
Their first deploys wait for step 4.3. The transit unseal box must exist before customer data.
The customer Keycloak database password stays on its host. Do not add it to OpenBao.

### Cloudflare master

Keep the master outside `secret/`. The gateway's certificate policy already grants broad access there.
Use the separate version-2 key/value mount, `kv-admin/`.
Bind the mint job's JSON Web Token role to GitHub OpenID Connect claims for repository, `main`, and environment.
Allow only that job to read the master, after a control-group approval with Samuel's YubiKey.
One approved read serves one mint batch. End the short OpenBao token after the batch.
An OpenBao token expiry does not revoke the provider token. Handle provider expiry and revoke separately.
Do not provide a human read path or a Bitwarden break-glass copy.
If the master is lost, Samuel creates a new one in the Cloudflare dashboard with his YubiKey.
Check the new master's gateway-only address filter before use.
Keep children narrow, short-lived, and bound to the job's address where the provider supports it.
Do not copy the old Bitwarden value into OpenBao.

### Recorded phase-2 moves

Only move keys with a recorded target in the design, register, or arcforgelabs/platform#221 comments:

- The Linode parent and its stack children, plus the Wazuh audit child.
- The Cloudflare stack keys and recorded runtime children. Use a maximum 92-day expiry for code-minted keys.
- The three plan keys for `plan/customers.env`: Linode read, Tailscale read, and Cloudflare plan.
- The Vultr keys for `svc-estate-read`, `svc-work-gateway`, and `svc-wazuh-host`.
- The ClawSweeper App private key. Its register note records the phase-2 move. GitHub requires console creation.

Use the register's dates and exceptions for each vendor.
Do not move every SOPS file or every Tailscale client by default.
State passphrases stay behind YubiKey protection in SOPS. Seal and recovery work belong to their existing owners.
Do not change OpenBao snapshot or audit keys in this work.
Do not move expired build keys, spent join keys, or retired deploy keys into OpenBao.
Tailscale join keys for `tag:customer` are single-use host inputs. Never store them in OpenBao.
The customers Cloudflare apply token lasts for one apply. Do not store it as a runner key.

For Vultr, resolve the current encrypted state copy before the batch.
Remove that copy through an approved code change, or record Samuel's accepted state-copy exception before cutover.
This proposal does not claim that provider output or state copies disappear.

### Linode parent and seven old tokens

Remainder owner: [arcforgelabs/platform#244](https://github.com/arcforgelabs/platform/issues/244).
The parent currently has a recorded SOPS location at `secrets/vendor-parents/linode.sops.yaml`.
Its proposed OpenBao path is `kv-admin/linode/parent`.
Require a YubiKey-gated control group and a short OpenBao token for each mint run.
Use the existing `scripts/linode/mint-token`. Do not add a second mint script.
Its OpenBao parent input and guarded login still need integration before this batch.
The parent needs Account, Linodes, and Firewalls read/write, plus Events read.
Routine children must not have Account write. Include Events read where the stack needs it.
Retire the SOPS parent copy only after the new parent path and all affected jobs pass their gates.

The [arcforgelabs/platform#231 read pass](https://github.com/arcforgelabs/platform/issues/231#issuecomment-6439441503) lists seven children and one parent.
The register groups six stack children; the seventh child has its own Wazuh row.
Recheck labels and consumers before each revoke. These are checklist entries, not permission to revoke.

| Old child label | Consumer to prove before revoke | Samuel's typed go and Deploy record |
|---|---|---|
| `platform-gateway-20261027` | Every apply file that shares this key; replace with separate stack keys | [ ] |
| `platform-estate-read-20261027` | Estate read job | [ ] |
| `platform-prod-forge-gateway-plan-20261027` | Gateway plan | [ ] |
| `platform-prod-forge-openbao-plan-20261027` | OpenBao host plan | [ ] |
| `platform-customers-plan-20261027` | Customers plan | [ ] |
| `platform-keycloak-host-plan-20261027` | Confirm a current consumer; if none, record that before revoke | [ ] |
| `wazuh-cloud-audit-20261027b` | Wazuh cloud audit job | [ ] |

`platform-parent-20261027` is separate from these seven children.
Its rotation and revoke need their own named go, approval tap, and Deploy record.
Do not restore already revoked labels from the historical sitting-B lists.

## Customer and runner policies

The [policy files](../../scripts/openbao/policies/) define three separate job shapes:

| Policy | Allowed access | Not granted |
|---|---|---|
| `customers-apply` | Create/update customer provider values | Read, list, metadata, retention, delete, destroy, patch, other paths |
| `openclaw-gateway` | Read customer provider values from the central deploy job | Write, list, other paths |
| `runner-plan-read` | Read the listed runner plan keys | Write, list, apply keys, vendor parents, customer provider values |

Use separate job identities with these policies. Never add `platform-gateway` to a narrow job token.
Policies combine their grants; a narrow policy cannot reduce the broad gateway policy.
The current `platform-gateway` policy already reads `secret/data/customers/+/provider` through `secret/*`.
It cannot read `kv-admin/`. Keep its existing deny rules intact.
The new `openclaw-gateway` policy supports the separate job role requested in arcforgelabs/platform#221.
It is not a role for a customer host.

The writer needs no metadata permission to write version-2 values.
Metadata update also permits retention changes, including `max_versions` and `delete_version_after`.
These settings can destroy old versions. Never grant metadata update to `customers-apply`.
Before customer apply, a separate trusted preparation job sets `custom_metadata.register_id`.
That job uses the existing gateway certificate identity and its `platform-gateway` policy.
Keep its credentials and token outside the apply job. Do not attach that policy to the apply identity.
The path list names this job as `metadata_writer`. It has no new policy grant.
The local test proves this separate metadata write, denied retention changes, normal value writes, and retained old versions.
See the [OpenBao version-2 policy rules](https://openbao.org/docs/secrets/kv/kv-v2/#acl-rules).

`scripts/openbao/init.sh` already loads `policies/*.hcl`. It needs no loop change.
Do not rerun init on the existing server. Load reviewed policies through a separately approved configuration change.
No new role binding, `kv-admin/` mount, parent policy, or control group is activated by this change.
Those gates belong to arcforgelabs/platform#220 and the later approved batch.
The customer Ansible role still reads its local file on this base commit.
The customer thread must replace that reader with OpenBao before step 5.2 can pass.
Runner jobs also need their OpenBao read and environment delivery before the plan-key gates can pass.

## Cutover and way back

For each concrete path:

1. Check the register id, fields, provider scopes, expiry, and approved writer and reader.
2. Set the metadata reference through the approved trusted job. For customers, use the separate preparation identity above.
3. Mint the replacement straight into OpenBao. Do not copy an old Bitwarden value.
4. Point the consumer at OpenBao through its approved identity.
5. Run the real consumer. Record the successful OpenBao read and the useful job result without values.
6. Obtain Samuel's typed go for the named old key's provider revoke.
7. Revoke the old provider key with a Deploy record.
8. Check that the old key fails and the consumer still works with the new key.
9. Record the new dates, removed copies, result, and commit in the register change and step issue.

Until provider revoke, the consumer can point back to its old key.
Keep that way back in its approved store, with a removal deadline.
After provider revoke, the way back is a new mint. An old OpenBao version cannot restore a revoked provider key.
Do not keep a Cloudflare master in Bitwarden as a way back after its move.

## Retire Bitwarden Secrets Manager

Owner: [arcforgelabs/platform#30](https://github.com/arcforgelabs/platform/issues/30).
Keep Bitwarden Password Manager for people. This checklist changes machine storage only.

- [ ] Prove a live OpenBao read and useful run for every surviving consumer.
- [ ] Search code, host jobs, and settings for Secrets Manager references, including `bws` and machine access tokens.
- [ ] Replace each active reference. Record a reason for any documentation-only match.
- [ ] Obtain Samuel's typed go for each named old provider key revoke and its Deploy record.
- [ ] Confirm each provider revoke and rerun its consumer.
- [ ] List the exact Bitwarden copies for removal, including the Cloudflare master copies.
- [ ] Obtain Samuel's typed go and a Deploy record for each named copy deletion. Samuel deletes human-vault items.
- [ ] Confirm no stored machine secrets remain in Secrets Manager.
- [ ] Obtain Samuel's typed go and Deploy records for each machine-token, machine-account, and project removal.
- [ ] Confirm no script or host depends on Secrets Manager.
- [ ] Obtain a separate typed go and Deploy record to turn Secrets Manager off.
- [ ] Obtain Samuel's go to close its supplier line. Record the result in arcforgelabs/platform#30.

Stop before deletion or shutdown if any consumer gate lacks evidence.
No mint, revoke, deletion, shutdown, gateway role run, or provider change forms part of this offline proposal.
