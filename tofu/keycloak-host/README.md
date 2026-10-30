# Keycloak host stack

The box that runs the Arc Forge sign-in (platform#170). Samuel chose
Keycloak, self-hosted, on 26 October 2026 (platform#175). One job on one
Linode: Keycloak and its own PostgreSQL. The realm itself is
[`tofu/keycloak`](../keycloak/README.md); the inside of the box is
[`ansible/roles/keycloak`](../../ansible/roles/keycloak/README.md).

```text
person   -> accounts.arcforge.au (Cloudflare, proxied)
         -> Cloudflare Tunnel: only ^/realms/arcforge/ and ^/resources/, else 404
         -> Keycloak 127.0.0.1:8080 -> PostgreSQL (docker network, no route out)
operator, gateway -> tailnet (tag:keycloak, 443 and 2222 only)
         -> tailscale serve https://prod-keycloak.tail652898.ts.net
         -> admin console and admin API
```

| Resource | What it is |
|---|---|
| `linode_instance.keycloak` | `prod-keycloak`, Linode 4GB (`g6-standard-2`, US$24 a month), Sydney, Ubuntu 26.04 LTS (latest LTS rule). Operator SSH key only, sshd on 2222 (cloud-init). No Linode Backup Service: the database dump is the backup. |
| `linode_firewall.keycloak` | Drops every inbound packet. cloudflared and Tailscale dial out. Attached when the box is made. |
| `tailscale_tailnet_key.join` | Single use, one hour, `tag:keycloak`. Tailscale SSH stays off (security#11). |
| `cloudflare_zero_trust_tunnel_cloudflared*` | The tunnel and its ingress: only `/realms/arcforge/` and `/resources/` (narrower than Keycloak's advice of `/realms/`), so the master realm, `/admin/`, `/metrics` and `/health` get a 404 at the edge. Zone rules and rate limits belong to `tofu/edge-rules` (PR #192), not here. |
| `cloudflare_dns_record.accounts` | `accounts.arcforge.au` CNAME to the tunnel, proxied, made after the ingress rules. |

This stack makes no bucket and no token. The backup bucket
`arcforge-keycloak-backups` comes from the one bootstrap apply
(`tofu/bootstrap`, platform#215), because making a bucket needs an
account-wide R2 right. Its writer key (object write on that bucket only) is
minted in the same credentials order and kept in OpenBao at
`platform/kv/keycloak-customer/r2-backup` (platform#193).

Output `host_secrets` (sensitive) holds the tunnel token. The runner writes
it, with `admin_client_secret` and the R2 writer key pair, to
`/etc/arcforge/secrets/keycloak/host.json` on the gateway (root, 0600).

## Apply

Nothing is applied yet. Each step is from prod-forge-gateway by Deploy
record:

1. Supplier record: Keycloak and PostgreSQL on our own box, Cloudflare Tunnel
   and the Google Workspace SMTP relay (all under existing suppliers), in
   arcforgelabs/business `docs/suppliers.md`. The box costs US$24 a month.
2. `tofu/tailscale`: merge the `tag:keycloak` grants (a separate pull request at step 5.1, because `tofu/tailscale` applies on merge).
   `tailscale serve` needs tailnet HTTPS certificates: `https_enabled = true`
   in `tofu/tailscale/main.tf`, which PR #183 (staff Keycloak) turns on.
3. `tofu/bootstrap` for the `keycloak-host` and `keycloak` state buckets,
   then `platform-tofu new-state-key tofu/keycloak-host`.
4. Env files `plan/` and `apply/keycloak-host.env`: `TF_VAR_linode_token`,
   `TF_VAR_tailscale_oauth_client` (auth_keys, `tag:keycloak`),
   `TF_VAR_operator_ssh_public_key`, `CLOUDFLARE_API_TOKEN` (Tunnel Write,
   DNS Write for arcforge.au, R2 Write, Account API Tokens Write) and the
   state bucket's `AWS_*`.
5. `platform-tofu apply tofu/keycloak-host <reviewed-40-character-commit>`.
6. Write `host.json`: `host_secrets` plus `admin_client_secret` (made on the
   gateway, 32 bytes of random hex, never printed).
7. `ansible-playbook playbooks/keycloak.yml --diff`.
8. Google Admin console (Samuel): allow the box's public IPv4 in the SMTP
   relay, sender `noreply@arcforge.au` as an alias on an existing user.
   Check SPF and DKIM for arcforge.au first.
9. Restore drill (role README) before the first customer account.

## Tests

```bash
tofu -chdir=tofu/keycloak-host init -backend=false && tofu -chdir=tofu/keycloak-host test
```
