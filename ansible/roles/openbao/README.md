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

## Identities in OpenBao

`scripts/openbao/init.sh` sets these up, then revokes the root token.

| Cert role | Key lives | Policy |
|---|---|---|
| `prod-forge-gateway` | `/etc/arcforge/secrets/openbao/` on the gateway | `platform-gateway`: `secret/*`, its own `svc-*` engines and `svc-*` policies, snapshot read. It cannot tune any other mount (so it cannot turn off audit HMAC), change auth, or change its own or the default policy. `scripts/openbao/test-local.sh` checks this |
| `openbao-snapshot` | `/etc/openbao/client/` on the OpenBao host | `raft-snapshot`: snapshot read only |

People sign in through Google with the key in a later step: it needs a
Google OAuth client. Until then, a change to sign-in needs a root token
from the recovery key (`bao operator generate-root`), revoked after use.
