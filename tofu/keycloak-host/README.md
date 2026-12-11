# Keycloak host stack

Two Sydney Linodes run Arc Forge customer sign-in. Cloudflare Tunnel sends
requests to both hosts. They share `arcforge-keycloak`, a PostgreSQL 18.7
database on PlanetScale in Sydney. The public issuer kept its original address.
See the [current and historical designs](../../docs/architecture/maps/customer-keycloak.html),
the [`tofu/keycloak` realm](../keycloak/README.md), and the
[`ansible/roles/keycloak` runbook](../../ansible/roles/keycloak/README.md).

## Current route

```text
accounts.arcforge.au -> Cloudflare Tunnel -> prod-keycloak   -> Sydney PlanetScale
                                         -> prod-keycloak-2 -> Sydney PlanetScale
```

The two hosts exchange encrypted cluster traffic over Tailscale. Each host has
its own Cloudflare connector. If a Keycloak service stops, its connector
withdraws so the other host can serve sign-in. The live failover checks passed
in both directions on 11 December 2026. See [#1877](https://github.com/arcforgelabs/platform/issues/1877).

## Original route

The original design ran self-hosted Keycloak and PostgreSQL 18.4 on one Sydney
Linode. On 11 December 2026, the gateway verified both live nodes, removed
the stopped PostgreSQL container and its Docker volume, and confirmed both
were gone. The volume on `prod-keycloak` had 97.7 MiB allocated.

The team verified recovery by restoring a current PlanetScale backup to
an isolated Sydney branch. The earlier pre-cutover recovery point was
waived after the gateway could not decrypt its R2 archive.

```text
person   -> accounts.arcforge.au (Cloudflare, proxied)
         -> Cloudflare Tunnel: only ^/realms/arcforge/ and ^/resources/, else 404
         -> Keycloak 127.0.0.1:8080 -> PostgreSQL (docker network, no route out)
operator, gateway -> tailnet (tag:keycloak, 443 and 2222)
         -> tailscale serve https://prod-keycloak.tail652898.ts.net
         -> admin console and admin API
```

| Resource | What it is |
|---|---|
| `linode_instance.keycloak` | `prod-keycloak`, Linode 4GB (`g6-standard-2`, US$24 a month), Sydney, Ubuntu 26.04 LTS (latest LTS rule). Operator SSH key only, sshd on 2222 (cloud-init). No Linode Backup Service: the database dump is the backup. |
| `linode_instance.peer["prod-keycloak-2"]` | The second Sydney 4GB host serves customer sign-in. First boot joins the existing `tag:keycloak` tailnet using its own one-time key. Ansible manages Keycloak and the Cloudflare connector. |
| `linode_firewall.keycloak` | Drops every inbound packet. cloudflared and Tailscale dial out. Attached when the box is made. |
| `tailscale_tailnet_key.join` | Single use, one hour, `tag:keycloak`. Tailscale SSH stays off (security#11). |
| `cloudflare_zero_trust_tunnel_cloudflared*` | The tunnel and its ingress: only `/realms/arcforge/` and `/resources/` (narrower than Keycloak's advice of `/realms/`), so the master realm, `/admin/`, `/metrics` and `/health` get a 404 at the edge. Zone rules and rate limits belong to `tofu/edge-rules` (PR #192), not here. |
| `cloudflare_dns_record.accounts` | `accounts.arcforge.au` CNAME to the tunnel, proxied, made after the ingress rules. |
| `admin-api.tf` | The console's one road to the Keycloak admin API: `accounts-admin.arcforge.au` on the same tunnel carries only `^/admin/realms/arcforge/organizations(/\|$)` and a person's realm role mappings (`users/<user ID>/role-mappings/realm` and `.../available`, for the account sign-in rule), else 404. Access app `Keycloak accounts admin API` admits only the service token `Platform console to Keycloak accounts admin API` (one year), and cloudflared checks the Access token. Keycloak then allows only what `console-accounts` holds (`tofu/keycloak` accounts.tf). Set `admin_api_hostname = ""` to drop the route. |

This stack makes no bucket and no API token. It makes one Access service
token (above); output `admin_api_service_token` (sensitive) is the only way
it leaves the state, to OpenBao `secret/keycloak-customer/admin-api-token`
through `platform-keycloak console-handoff <main SHA>` (Arc: `1212
keycloak-console-handoff SHA`)
(fields `client_id`, `client_secret`) and then to the console Worker secrets
`KEYCLOAK_ACCESS_CLIENT_ID` and `KEYCLOAK_ACCESS_CLIENT_SECRET`. Register
row `keycloak-admin-api-service-token`. Output `admin_api_origin` is the
console's plain `KEYCLOAK_ADMIN_ORIGIN`.

The admin route needs two more Cloudflare permissions in this stack's keys:
Access: Apps and Policies, and Access: Service Tokens (Read in
`plan/keycloak-host.env`, Write in `apply/keycloak-host.env`). The fixed job
`platform-order-setup keycloak-host-key-scopes <main SHA>` (Arc:
`1212 keycloak-host-key-scopes SHA`, named go) adds them before the first
plan with the route, by journal: `mint-token rotate` with the
`[add_perms_file]` rows of `docs/secrets/cloudflare-rotation.toml` replaces
both tokens with one device approval and deletes the old ones. Until then
the plan fails at the first Access read.

The backup bucket
`arcforge-keycloak-backups` comes from the one bootstrap apply
(`tofu/bootstrap`), because making a bucket needs an
account-wide R2 right. Its writer key (object write on that bucket only) is
minted in the same credentials order and kept in OpenBao at
`secret/keycloak-customer/r2-backup` (kv-v2 mount `secret/`).

Output `host_secrets` (sensitive) holds the tunnel token. `sudo
platform-keycloak keys` copies it to OpenBao once, at
`secret/keycloak-customer/tunnel`, next to `admin-client` and `r2-backup`.
The gateway reads the three at deploy; the box never calls OpenBao. No key
stays in a file on the gateway.

## Provision the second production host

Inspect `platform-tofu plan tofu/keycloak-host --keycloak-production-peer-only`
from the reviewed source through the read-only sandbox. Then use
`platform-tofu apply tofu/keycloak-host FULL_SHA --keycloak-production-peer-only`
through the installed ordinary gateway route. The saved plan may create the
second host and its one-time enrollment key using the existing closed
firewall. A retry can verify a valid key or replace an invalid or expiring
key for a host which has yet to be created. This keeps provisioning separate
from the tunnel rotation below.

## Single connector token rotation

Use this path when the owner accepts a short break in customer sign-in.
The gateway changes the secret on the existing Cloudflare tunnel. It keeps
the same tunnel, DNS, ingress, Keycloak server and database.

1. Open a journal for the exact reviewed main commit. Confirm there is one
   healthy original connector. Run `keycloak-connector-token-check SHA`.
   It must confirm the saved token, OpenBao and the original connector agree
   without writing or restarting anything.
2. Inspect `platform-tofu plan tofu/keycloak-host --keycloak-tunnel-only`
   using the reviewed source. The apply checks the saved plan for the same
   target. For first adoption, accept exactly the creation of the 32-byte
   random value and the tunnel's in-place secret update. Refuse any replacement,
   deletion, or unrelated changes. The provider uses the existing tunnel ID.
   Do not manually disconnect the old connector at Cloudflare.
3. Use `keycloak-tunnel-rotate SHA` after the exact YubiKey approval. The
   gateway checks the actual saved plan for the same two actions before it
   applies it. After the receipt confirms the new token is in encrypted
   state, run `keycloak-connector-token-sync SHA` under its own exact approval.
   This job updates the existing OpenBao version and restarts only the
   original connector. It verifies that the connector opened a connection
   with Cloudflare and that public discovery answers.
4. Confirm the tunnel is healthy in Cloudflare and complete a fresh customer
   sign-in. Record the actual rotation date and close the journal.

Run the provider apply and connector sync in the same attended journal.
Wait for the apply receipt before starting sync. Do not overlap this with
another Keycloak host apply or tunnel rotation.

If the apply fails or its result is uncertain, keep the connector running and
reconcile Cloudflare and the saved state before retrying. If the sync is
interrupted, retry only the same sync after checking its receipt. The host
keeps a restart marker until the connector and public sign-in route answer.
Do not restore the old token because Cloudflare no longer accepts it for new
connections.

## Apply

Deploy #677 built prod-keycloak and applied the application realm on 4 November 2026.
Arc verified both the saved host outputs and public discovery on 6 November.
The Linode ID is 110116822. The issuer is https://accounts.arcforge.au/realms/arcforge.
This proves deployment, not customer onboarding or complete recovery acceptance.
The steps below describe the controlled deployment path, not an instruction to repeat it.
Its keys come from OpenBao. No interim keys are used.
Agents run each step on prod-forge-gateway as an operator,
through a root wrapper that fetches a commit on main (`<sha>` below). Every
live apply has a journal and Samuel's typed go.

1. Supplier record: Keycloak and PostgreSQL on our own box, Cloudflare Tunnel
   and Cloudflare Email Service (all under existing suppliers), in
   arcforgelabs/business `docs/suppliers.md`. The box costs US$24 a month.
2. `tofu/tailscale`: the `tag:keycloak` grants (operators and workstation-01
   to 443, the gateway to 443 and 2222) are in `policy.hujson`. They go live
   only after review, required checks and merge, through a separate explicit
   [manual gateway cut](../../docs/gateway-access.md#manual-deployment-cuts)
   of `tofu/tailscale`, with selected main source and a journal. Merge
   alone changes no live grant. `tailscale serve` needs tailnet HTTPS certificates; they
   are already on for the tailnet (an Owner setting, `tofu/tailscale/main.tf`).
3. `sudo platform-role-self <sha>`: makes `/root/.ssh/keycloak-deploy` once,
   its SSH config block, and puts its public half in the plan and apply env
   files as `TF_VAR_gateway_ssh_public_key` (`platform_deploy_keys`).
4. `platform-tofu new-state-key tofu/keycloak-host` and `tofu/keycloak` (the
   state buckets come from `tofu/bootstrap`). Env files `plan/` and
   `apply/keycloak-host.env`: `TF_VAR_linode_token` (`linode-mint-token`),
   `TF_VAR_tailscale_oauth_client` (auth_keys, `tag:keycloak`),
   `CLOUDFLARE_API_TOKEN` (`mint-token`: Tunnel Write and DNS Write for
   arcforge.au) and the state bucket's `AWS_*`. The `tofu/keycloak` mail
   token goes to OpenBao, not to its env files: `mint-token --fields cf
   --openbao-path keycloak-customer/mail` (Email Sending Write).
5. `sudo platform-tofu apply tofu/keycloak-host <main commit>`.
6. `sudo platform-keycloak keys <sha>`: the tunnel token to OpenBao, a new
   admin client secret (32 random bytes) to OpenBao, each once
   (check-and-set 0), and a check that the R2 writer key is there
   (`mint-token mint ... --openbao-path keycloak-customer/r2-backup
   --allow-ip <ip>`; the addresses are the `public_ips` output,
   `sudo -n platform-tofu list-outputs tofu/keycloak-host`).
7. `sudo platform-keycloak playbook <sha>`.
8. `sudo platform-keycloak realm <sha>`: `tofu/keycloak` with the admin
   client from OpenBao.
9. Mail needs no step here: `tofu/keycloak` sends through Cloudflare Email
   Service with a token, not by the box's address. No Google
   Admin relay rule for this box.
10. Restore drill (role README) before the first customer account.

## Tests

```bash
tofu -chdir=tofu/keycloak-host init -backend=false && tofu -chdir=tofu/keycloak-host test
```
