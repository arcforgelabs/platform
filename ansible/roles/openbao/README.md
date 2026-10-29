# Role: openbao

Configures `prod-forge-openbao` (platform#25). The host comes from
[`tofu/prod-forge-openbao`](../../../tofu/prod-forge-openbao/README.md).

| Part | How |
|---|---|
| OpenBao | 2.7.1 from the GitHub release `.deb`, checked by sha256, held at that version. Own systemd unit: user `openbao`, no core dumps, read-only system |
| Storage | Integrated Raft at `/var/lib/openbao/raft`, one node |
| Seal | Static seal. The 32-byte key comes from `secrets/openbao/seal-key.sops.yaml`, decrypted on the gateway and passed on stdin to `/etc/openbao/seal/<id>.key` (`root:openbao 0440`). It is never in argv, a log or a diff. The play stops if the host holds a key with another id, or a file whose sha256 differs from the SOPS key |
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

The recipients are in [`.sops.yaml`](../../../.sops.yaml).

The snapshot key writes to `arcforge-openbao-snapshots` only.
The role writes its endpoint to `/etc/openbao/backup/r2.env` and its credentials to `/etc/openbao/backup/r2.curlrc`.
The planned audit key is `openbao-audit-writer` ([platform#219](https://github.com/arcforgelabs/platform/issues/219)).
It grants bucket-wide object access to `arcforge-platform-deploy-log`, restricted to the public Internet Protocol (IP) addresses of `prod-forge-openbao`.
The shipper writes under `openbao-audit/`. This prefix is an upload path, not an access limit.
[Cloudflare scopes R2 tokens to buckets](https://developers.cloudflare.com/r2/api/tokens/#access-policy).
`scripts/cloudflare/mint-token` sets bucket resources and source address conditions. It cannot set a prefix condition.
The key can reach deploy records outside `openbao-audit/`; bucket locks provide separate protection against replacement and deletion.
Ark must sign off on this scope in [platform#219](https://github.com/arcforgelabs/platform/issues/219) before minting.
The role writes its endpoint to `/etc/openbao/backup/r2-audit.env` and its credentials to `/etc/openbao/backup/r2-audit.curlrc`.
Only root can read these files.

After Ark signs off and Samuel types go on the gateway, mint the audit key there.
Place it in `/etc/arcforge/secrets/openbao/audit-writer.env`.
Use `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID` and `R2_SECRET_ACCESS_KEY`, as in `r2-writer.env`.
Then run `scripts/openbao/gateway-bootstrap.sh` through `platform-openbao bootstrap` and open a pull request with the encrypted file.
The bootstrap creates `audit-writer.sops.yaml` only when the env file exists.
Until the encrypted file exists, the role skips both audit credential tasks and keeps the shipper on `r2.env` and `r2.curlrc`.
This keeps the old credential path; it does not grant the snapshot key access to the audit bucket.
After that pull request merges, the next role run switches the shipper to the audit files.
Do not add an empty secret file.

## Identities in OpenBao

`scripts/openbao/init.sh` sets these up, then revokes the root token.

| Cert role | Key lives | Policy |
|---|---|---|
| `prod-forge-gateway` | `/etc/arcforge/secrets/openbao/` on the gateway | `platform-gateway`: `secret/*`, its own `svc-*` engines and `svc-*` policies, snapshot read. It cannot tune any other mount (so it cannot turn off audit HMAC), change auth, or change its own or the default policy. `scripts/openbao/test-local.sh` checks this |
| `openbao-snapshot` | `/etc/openbao/client/` on the OpenBao host | `raft-snapshot`: snapshot read only |

People sign in through Google with the key in a later step: it needs a
Google OAuth client. Until then, a change to sign-in needs a root token
from the recovery key (`bao operator generate-root`), revoked after use.
