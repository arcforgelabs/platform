# Role: openbao

Configures `prod-forge-openbao` (platform#25) and the transit unseal box
`prod-forge-openbao-unseal` (platform#675). Both hosts come from
[`tofu/prod-forge-openbao`](../../../tofu/prod-forge-openbao/README.md).
`openbao_seal` picks the seal: `static` (the default, the main host),
`migrate` and then `transit` (the main host's seal move to the unseal box,
platform#675), or `shamir` (the unseal box only; set in the inventory group
`openbao_unseal`, run by `playbooks/openbao-unseal.yml`). The first task stops
on any other pair.

| Part | How |
|---|---|
| OpenBao | 2.7.1 from the GitHub release `.deb`, checked by sha256, held at that version. Own systemd unit: user `openbao`, no core dumps, read-only system |
| Storage | Integrated Raft at `/var/lib/openbao/raft`, one node |
| Seal | `shamir` (unseal box): OpenBao's default seal, no seal stanza. Its one share is in `secrets/recovery/openbao-unseal-init-<UTC>.sops.json`, for the YubiKeys only, so after a restart it waits for `scripts/openbao/unseal-ceremony.sh`. `static` (main host, `tasks/static-seal.yml`): the 32-byte key comes from `secrets/openbao/seal-key.sops.yaml`, decrypted on the gateway and passed on stdin to `/etc/openbao/seal/<id>.key` (`root:openbao 0440`). It is never in argv, a log or a diff. The play stops if the host holds a key with another id, or a file whose sha256 differs from the SOPS key. `migrate` (main host): a fresh snapshot first, then the static stanza marked `disabled = "true"` plus `seal "transit"` (the unseal box, key `openbao-autounseal`); OpenBao restarts sealed in migration mode, and `platform-openbao seal-migrate` finishes it with the recovery key. `transit` (main host, after the move): the transit stanza only. Its token comes from `secrets/openbao/transit-token.sops.yaml` to `/etc/openbao/seal/transit.env` (`root 0600`, `BAO_TOKEN`, `tasks/transit-seal.yml`) |
| TLS | Tailscale HTTPS certificate for the tailnet name, renewed weekly. The private key is made on the host |
| Network | Listens on 8200. The Linode Cloud Firewall (attached at create time) drops all inbound traffic; the `openbao_guard` nftables table drops 8200 and 8201 on every interface except `lo` and `tailscale0`, and `openbao.service` requires it. The same table drops SSH (22) off the tailnet. sshd is key-only with the gateway's deploy key; Tailscale SSH stays off (security#11), and the role fails if it is on |
| Snapshots | `openbao-snapshot.timer`, hourly: signs in with the host's own client certificate (cert role `openbao-snapshot`, policy `raft-snapshot`), saves a Raft snapshot and uploads it to R2 `arcforge-openbao-snapshots/<host>/YYYY/MM/DD/` |
| Audit | File audit device declared in the config. `openbao-audit-ship.timer`, hourly: rotates the file (SIGHUP), gzips it and uploads it to the locked bucket `arcforge-platform-deploy-log/openbao-audit/<host>/` |
| Updates | Unattended security updates. OpenBao and Tailscale are held |

## SOPS inputs

`secrets/` holds SOPS files only. `scripts/openbao/gateway-bootstrap.sh`
writes them on the gateway; no person handles a value.

| File | Keys |
|---|---|
| `secrets/openbao/seal-key.sops.yaml` | `seal_key_id_unencrypted`, `seal_key_b64` |
| `secrets/openbao/r2-writer.sops.yaml` | `r2_account_id`, `r2_access_key_id`, `r2_secret_access_key` |
| `secrets/openbao/audit-writer.sops.yaml` | `r2_account_id`, `r2_access_key_id`, `r2_secret_access_key` |
| `secrets/recovery/openbao-init-<UTC>.sops.json` | the init output; the YubiKeys, plus the paper key once made |
| `secrets/recovery/openbao-unseal-init-<UTC>.sops.json` | the unseal box's init output (one Shamir share, the revoked root token); the YubiKeys only |
| `secrets/openbao/unseal-r2-writer.sops.yaml` | the unseal box's own R2 key (`r2_account_id`, `r2_access_key_id`, `r2_secret_access_key`): its snapshots and its audit logs |
| `secrets/openbao/transit-token.sops.yaml` | `token`: the main OpenBao's transit seal token on the unseal box; the gateway and the YubiKeys |

The recipients are in [`.sops.yaml`](../../../.sops.yaml).

The snapshot key writes to `arcforge-openbao-snapshots` only.
The role writes its endpoint to `/etc/openbao/backup/r2.env` and its credentials to `/etc/openbao/backup/r2.curlrc`.
The audit job uses a separate key, `openbao-audit-writer` ([platform#219](https://github.com/arcforgelabs/platform/issues/219)).
It writes only under `arcforge-platform-deploy-log/openbao-audit/`, from the public addresses of `prod-forge-openbao` only.
The unseal box has its own key, `openbao-unseal-r2-writer` (#675): object write on both buckets, from the unseal box's addresses only. The inventory points both of its R2 files at `unseal-r2-writer.sops.yaml`. Each host's key works only from that host, so one stolen key cannot write from another place.
The role writes its endpoint to `/etc/openbao/backup/r2-audit.env` and its credentials to `/etc/openbao/backup/r2-audit.curlrc`.
Only root can read these files.

After Samuel types go on the gateway, mint the audit key there.
Place it in `/etc/arcforge/secrets/openbao/audit-writer.env`.
Use `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID` and `R2_SECRET_ACCESS_KEY`, as in `r2-writer.env`.
Then run `scripts/openbao/gateway-bootstrap.sh` through `platform-openbao bootstrap` and open a pull request with the encrypted file.
The bootstrap creates `audit-writer.sops.yaml` only when the env file exists.
Merge that pull request before the role run. Do not add an empty secret file.

## Transit token renewal evidence

Before a planned main restart, use the reviewed fixed diagnostic on the gateway:

```sh
sudo -n platform-openbao transit-check <40-character commit on main>
```

The installed gateway wrapper must include this step.
Use the admitted gateway window and record its result in the owned Deploy.
The diagnostic reads the actual deployed token on the main host.
It performs token lookup on the transit server without a renewal or another write.
Only timestamps, TTL and period reach the result.
The check requires an orphan24-hour token with only the `openbao-autounseal` policy.
A renewal must follow creation, and TTL must remain positive.
A failure means that restart readiness remains unproved.
Keep the main host running and resolve the reported failure before a planned restart.
A passing result proves past renewal, not future availability or recovery.
This check does not grant secret access, install the wrapper or authorize a restart.

## Transit restore drill

The drill inventory selects the transit seal and a separate encrypted token input.
It uses `secrets/openbao/drill-transit-token.sops.yaml`, with the `token` field.
The first role task rejects a static drill or the production token input.
The role also checks the actual local tailnet identity before host changes.
It requires the drill hostname, its DNS name and only `tag:openbao-drill`.
An existing production tag does not qualify, even beside the drill tag.
This check does not migrate an old device or install the required network policy.
The source policy lets the drill reach only the unseal API on port 8200.
Only the gateway can reach the drill on ports 22 and 8200.
No drill grant reaches production voters or cluster port 8201.
Tailscale must accept the native policy tests during the admitted apply.
First-boot tagging does not retag an existing host.
Verify the live device identity and current grants before restore.
The drill host and its custody must qualify before credential placement.
Deliver these restore prerequisites before voter provisioning.
The voter patch retains its guard against legacy production-tag devices.
The drill uses the existing `openbao-autounseal` key on the unseal box.
The token file path separates inputs; it does not prove that the token values differ.

This configuration is one prerequisite, not a complete live restore route.
Do not run the role until the isolated host and its network policy are admitted.
Mint a distinct drill token through the admitted ceremony.
Record its accessor for exact revocation after the drill.
The existing transit policy cannot revoke itself.
Do not copy the production token or widen that policy.
Keep the encrypted input and its secret register entry in the credential change.
The drill has no backup client identity, R2 writer credentials or upload jobs.
The role refuses a target with backup directories, scripts or units before it changes the host.
It does not erase unknown files or stop unknown jobs.
Rebuild the owned disposable target when this check fails.
Production hosts retain their existing backup configuration and timers.
The restored gateway identity and token cleanup still require separate custody checks.

`python3 -I ansible/roles/openbao/tests/test-transit-drill.py` exercises the actual admission task and HCL template.
It uses native Ansible with local files, synthetic host facts and no secrets.
It does not install packages, start services or contact a host.
The restore script repeats target admission before source login or snapshot download.
It requires a trusted SSH host key, the separate drill identity and a fresh transit seal.
`python3 -I scripts/openbao/test-restore-drill.py` tests that shell boundary with synthetic SSH and API responses.
Admission fixtures stop at source login. A separate failure case checks task-owned token cleanup.
The restore script revokes its current login token when an operation fails.
It reports failed revocation without printing the token. It does not use a caller token.
These synthetic cases do not prove restoration, SSH custody or live revocation.
The retained real Bao restore proof covers synthetic loopback data only.
Production upload, renewal, restore and cleanup receipts remain required by #778.

## Identities in OpenBao

`scripts/openbao/init.sh` sets these up, then revokes the root token.

| Cert role | Key lives | Policy |
|---|---|---|
| `prod-forge-gateway` | `/etc/arcforge/secrets/openbao/` on the gateway | `platform-gateway`: `secret/*`, its own `svc-*` engines and `svc-*` policies, snapshot read. It cannot tune any other mount (so it cannot turn off audit HMAC), change auth, or change its own or the default policy. `scripts/openbao/test-local.sh` checks this |
| `openbao-snapshot` | `/etc/openbao/client/` on the OpenBao host | `raft-snapshot`: snapshot read only |

People sign in through Google with the key in a later step: it needs a
Google OAuth client. Until then, a change to sign-in needs a root token
from the recovery key (`bao operator generate-root`), revoked after use.

## Isolated drill token (#778)

The fixed `platform-openbao drill-token-mint SHA` operation uses the unseal host, not the main host.
The workstation runs `scripts/openbao/drill-token-ceremony.sh mint SHA`.
Samuel supplies the YubiKey PIN and touch.
The share travels through stdin to the existing root-generation owner.
The operation revokes its temporary root token before success.
It creates no standing administrative policy or token.

The drill token has only `openbao-autounseal`, orphan status, and a 24-hour renewal period.
It uses the same transit key as the source snapshot.
It cannot read, rotate, export or delete that key.
The fixed input is `secrets/openbao/drill-transit-token.sops.yaml`.
It contains the token and its accessor under SOPS.
The wrapper retains encrypted output for a separate credential PR.
It refuses pending output or an existing server-side drill token before another mint.
Do not retry an uncertain mint.
First reconcile the encrypted output and the server-side token inventory.

The workstation runs `scripts/openbao/drill-token-ceremony.sh revoke SHA` after the owned restore stops.
The fixed revoke checks the encrypted accessor against the drill display name and policy.
It refuses a main-token accessor.
It revokes only that accessor and checks that lookup fails while the server remains available.
A failed mint attempts both drill-token and temporary-root cleanup.
A cleanup warning is not proof of revocation.
Keep the drill stopped until the named owner resolves that gap.
Keep the encrypted accessor until exact revocation has a receipt.
Remove the encrypted input only through the later named cleanup PR.

Source support grants no live mint, secret read, role run, restore or host spend.
Use the existing Deploy record, admitted job and exclusive coordinator slot.
Review the encrypted credential PR before placement.
Actual SSH custody, YubiKey use, network denial and restored gateway identity remain live acceptance gates.

The owner proof is `python3 -I scripts/openbao/test-drill-token.py`.
It uses real OpenBao 2.7.1 and checksum-pinned SOPS with synthetic loopback data.
SSH identity and routing remain fixtures.
The proof covers root generation, encrypted handover, exact revocation, failure cleanup and refusal of duplicate tokens.
It also refuses a main accessor and preserves another open recovery flow.
Its native cryptographic lifecycle takes about 13 seconds.
A cheaper mock cannot prove actual token rejection or SOPS custody.
This is a new operation, not a reproduced stock defect.
