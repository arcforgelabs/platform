# Handover: build OpenBao for Arc Forge

To: the agent or engineer who builds OpenBao.
From: Arc Forge security work, 26 Oct 2026. Updated 29 Oct 2026.
Full plan with reasons: `arcforgelabs/security` → `plans/openbao-deployment.md`.
Diagram page: https://claude.ai/artifact/DrNbk7NWcAT1sg8xD1JNL3 (private to Samuel; ask him to share it if you cannot open it).

## Where to pick up

| Item | State on 29 Oct 2026 |
|---|---|
| Plan | Written: `plans/openbao-deployment.md`. **Not approved yet.** |
| Diagram page | https://claude.ai/artifact/DrNbk7NWcAT1sg8xD1JNL3 (private to Samuel) |
| Live systems | **Nothing built.** No `bao-1` host, no OpenBao, no tokens minted. |
| Decisions | Five open questions, below. Samuel will not answer them from this plan alone. They go to a separate decision project that prepares visuals for each choice. |
| Dependencies | Staff Keycloak: `runbooks/linode-sso-keycloak.md` (separate handover). Monitoring on `wazuh-1`: separate handover. Neither blocks steps 2 to 5. |
| Next action | Step 1 is blocked until that decision project returns answers. Do not start step 2 on the defaults without Samuel's yes. |

### Open decisions (default in bold)

1. Host: **a dedicated VM `bao-1`**, or the gateway for now.
2. Unseal: **manual Shamir 2-of-3, PGP-encrypted to YubiKey A, YubiKey B and a paper key**, or cloud key service auto-unseal.
3. Who holds share 3 (the paper key), and where. No default: Samuel must say.
4. Backup target: **Backblaze B2 with Object Lock**, or Cloudflare R2.
5. Wait for the staff Keycloak: **no; build steps 2 to 5 now and add sign-in at step 6**, or wait.

## Your job

Build a single-node OpenBao server, wire it into OpenTofu, and move the first secrets into it. Follow the steps in order. Stop at every **GATE** and ask Samuel. Do not change any live system that is not named here.

## Hard rules

1. Never print, log, commit or paste a secret value. Pass values through stdin or `0600` files. Record only fingerprints (first 16 hex of SHA-256), last 4 characters and length.
2. Recurring automation never reads Bitwarden (the human vault).
3. One machine identity per host, per job. Read-only where possible.
4. OpenBao must not run on the gateway, prod-forge-work, or the staff Keycloak host. No agent bots or bot shells on the OpenBao host.
5. OpenBao must not depend on Keycloak to start or unseal. Keycloak must not depend on OpenBao to start.
6. Revoking OpenBao access does not stop a running app. To kill a credential, revoke it at the provider.
7. Infra is code: OpenTofu only (not Terraform). Pin OpenBao and provider versions.

## Context you need

- 24 Oct 2026: a Cloudflare account token leaked from a plaintext "secret card" on a shared box. See `incidents/2026-10-24-pwned-by-ark-cf-token.md`.
- 25 Oct 2026: Samuel deleted almost all Cloudflare tokens on purpose. Only `arc-forge-master` (account token, about 400 permissions) and the arcforge.au Tunnel token remain. Gateway DNS automation (`arc-forge-dns-automation`, `/etc/arcforge/secrets/cloudflare.env`) and the OpenClaw R2 backups on Arc, Gandalf and Wit are expected to be broken. The old `platform-*` Terraform R2 tokens were deleted on purpose.
- Gateway and prod-forge-work are on the Tailscale tailnet. Org-key use happens only from the gateway.
- Identity provider: a separate small **staff Keycloak**, reachable only over Tailscale, realm `staff`. It is being built for Linode SAML SSO by another thread; its handover is `/mnt/project-files/handovers/linode-sso-keycloak.md` (plan: `runbooks/linode-sso-keycloak.md`, PR #14). OpenBao OIDC is a second client on it.
- Grafana Cloud is the alerting and log target.

## Target

```text
Cloudflare / Linode / B2 (upstream)
        │  OpenTofu mints scoped, 90-day tokens
        ▼
OpenBao on bao-1 (KV v2 at kv/, Raft, tailnet only)
        │  OpenBao Agent (AppRole, bound to host tailnet IP)
        ▼
/etc/arcforge/secrets/<name>.env  (root, 0600)  →  app
```

## Steps

### 1. GATE: Samuel approves the plan

Ask Samuel to confirm the decisions at the end of `plans/openbao-deployment.md`. Defaults if he says "go with the recommendations": dedicated VM, Shamir 2-of-3 with YubiKeys, B2 Object Lock backups, build now and add OIDC later.

### 2. Host `bao-1` (OpenTofu stack `infra/openbao`)

- Linode 2 GB shared, Debian 13, same region as the gateway. Linode Backups on.
- Linode Cloud Firewall: inbound drop all. Outbound allow.
- cloud-init: unattended security upgrades, swap off, core dumps off, Tailscale join (auth key from Samuel, one-use, tagged `tag:bao`), install OpenBao (pinned), systemd unit with `LimitMEMLOCK=infinity`.
- Tailscale ACL: `tag:bao` port 8200 from the gateway, prod-forge-work, the GitHub runner path you choose, and Samuel's devices. Nothing else.
- TLS: `tailscale cert bao-1.<tailnet>.ts.net`, renewal timer, reload OpenBao after renewal.
- `/etc/openbao/openbao.hcl`:

```hcl
ui            = true
disable_mlock = false
cluster_name  = "arcforge"
api_addr      = "https://bao-1.<tailnet>.ts.net:8200"
cluster_addr  = "https://bao-1.<tailnet>.ts.net:8201"
storage "raft" {
  path    = "/var/lib/openbao/raft"
  node_id = "bao-1"
}
listener "tcp" {
  address       = "<tailscale-ip>:8200"
  tls_cert_file = "/etc/openbao/tls/cert.pem"
  tls_key_file  = "/etc/openbao/tls/key.pem"
}
```

**Check:** `bao status` from the gateway works (sealed, not initialised). Port 8200 and 22 are closed from the public internet.

### 3. GATE: init ceremony (Samuel present)

Samuel provides three PGP public keys: YubiKey A, YubiKey B, offline paper key.

```text
bao operator init -key-shares=3 -key-threshold=2 \
  -pgp-keys="yubikey-a.asc,yubikey-b.asc,paper.asc" \
  -root-token-pgp-key="yubikey-a.asc"
```

- Give the encrypted output to Samuel. Do not keep a copy anywhere else.
- Samuel unseals with two shares.
**Check:** `bao status` shows unsealed. Samuel confirms each share decrypts.

### 4. Audit, snapshots, backups

- Audit devices: `file` at `/var/log/openbao/audit.log` (logrotate, keep 30 days) and `syslog`. Two devices, so one failure does not block requests.
- Grafana Alloy on `bao-1` ships the audit log to Grafana Cloud Loki.
- Wazuh agent on `bao-1` with active response off and remote commands off. Its key and the Grafana push token are hand-placed runtime files on `bao-1` (root, `0600`), not read from OpenBao. Monitoring plan: `/mnt/project-files/handovers/wazuh-grafana-monitoring.md`.
- B2 bucket `arcforge-bao-snapshots`, Object Lock compliance mode, 30 days. B2 key: that bucket only, `writeFiles` and `listFiles`, no `deleteFiles`.
- Snapshot AppRole `bao-snapshot` with policy `read` on `sys/storage/raft/snapshot`.
- systemd timer hourly: snapshot → `age` encrypt to Samuel's two age recipients (`age-plugin-yubikey` recipient and paper recipient) → upload to B2. Retention 48 hourly, 30 daily, 12 monthly.
- Grafana alerts: root token created or used; policy, auth or audit change; seal or unseal; audit device failure; more than 10 failed logins in 5 minutes; any read of `kv/data/infra/*/minter` or `kv/data/infra/linode/tofu` outside an apply run; newest snapshot older than 2 hours; any secret with `expires_at` within 14 days.

**Check:** one snapshot lands in B2. A restore test into a throwaway VM unseals and reads a canary secret. Destroy the throwaway VM.

### 5. Config as code (OpenTofu stack `infra/openbao-config`, provider `hashicorp/vault`)

- KV v2 at `kv/`. Transit at `transit/` with key `tofu-state`.
- Policies: `bao-admin`, `bao-operator` (rw `kv/apps/*`, `kv/hosts/*`; no `kv/infra/*`), `bao-reader` (metadata only), `tofu-plan` (read `kv/metadata/*`, use transit `tofu-state`), `tofu-apply` (read `kv/infra/*`, write `kv/hosts/*`, use transit), one `host-<host>-<job>` policy per consumer (read its own path only).
- AppRole at `auth/approle`: one role per host and job. `secret_id_bound_cidrs` and `token_bound_cidrs` = that host's tailnet IP/32. `token_ttl=20m`, `token_max_ttl=1h`. Deliver `secret_id` response-wrapped, TTL 10 minutes.
- JWT at `auth/jwt` for GitHub Actions: `oidc_discovery_url=https://token.actions.githubusercontent.com`, `bound_audiences=https://github.com/arcforgelabs`. Roles `tofu-plan` (bound `repository`) and `tofu-apply` (bound `repository`, `ref=refs/heads/main`, `environment=production`).
- OpenTofu state encryption for every stack: `key_provider "openbao"` using transit key `tofu-state`.
- Every KV secret gets `custom_metadata`: `provider, token_name, token_id, scope, consumer, runtime_path, expires_at, revoke_url, fingerprint, minted_by`.

**Check:** the `tofu-plan` role cannot read `kv/data/infra/cloudflare/minter`.

### 6. Human sign-in (after the staff Keycloak is live)

- In Keycloak realm `staff`: confidential client `openbao`; redirect URIs `https://bao-1.<tailnet>.ts.net:8200/ui/vault/auth/oidc/oidc/callback` and `http://localhost:8250/oidc/callback`; groups mapper (claim `groups`); groups `bao-admins` (Samuel), `bao-operators`, `bao-readers`; authentication flow override `openbao-browser`, copied from `linode-browser` (no Cookie step, WebAuthn passwordless, YubiKey AAGUIDs only, user verification required).
- In OpenBao: `auth/oidc`, role `default`, `bound_audiences=openbao`, `oidc_scopes=openid,profile,groups`, `groups_claim=groups`, `token_ttl=1h`, `token_max_ttl=8h`. External groups map the three Keycloak groups to the three policies.

**Check:** Samuel logs in with a YubiKey touch from the UI and the CLI. A `bao-readers` user cannot read a value. Then revoke the initial root token.

### 7. GATE: new Cloudflare minter

- Samuel creates, by hand, an account token with API Tokens Write plus only the read rights the stacks need, 90-day expiry. He writes it to `kv/infra/cloudflare/minter` himself (stdin).
- After step 8 passes, Samuel deletes `arc-forge-master`.

### 8. Pilot: gateway DNS automation

- OpenTofu (`tofu-apply`) mints a `cloudflare_api_token` with DNS Edit on the needed zones, 90 days, and writes it to `kv/hosts/gateway/cloudflare-dns` with register metadata.
- AppRole `gateway-dns`. OpenBao Agent on the gateway renders `/etc/arcforge/secrets/cloudflare.env` (root, `0600`), keeps the variable name the service already reads, then restarts `arc-forge-dns-automation`.

**Check:** DNS automation runs green. The audit log shows the agent's read. No plaintext copy exists elsewhere on the gateway.

### 9. Waves 2 and 3

For each item: mint new → write KV with metadata → agent renders → restart → prove healthy → revoke old (if any still exists).

| Path | What | Consumer |
|---|---|---|
| `kv/hosts/<host>/r2-litestream` | R2 token for one bucket, Object Read and Write. Access key id = token id; secret = SHA-256 of token value. | litestream on that host |
| `kv/hosts/<host>/r2-openclaw-backup` | R2 token for OpenClaw backups | Arc, Gandalf, Wit backup jobs |
| `kv/infra/linode/tofu` | Linode token for OpenTofu (Linodes, Firewalls, Domains, Object Storage), 90 days. **Samuel mints this by hand.** | `tofu-apply` |
| `kv/hosts/wazuh-1/linode-events` | Linode read-only token for `/account/events` and `/account/logins` | Cloud audit poller on `wazuh-1` |
| `kv/hosts/wazuh-1/cloudflare-audit` | Cloudflare token, audit log read only (minted with the new minter) | Cloud audit poller on `wazuh-1` |
| `kv/hosts/wazuh-1/tailscale-audit` | Tailscale API key for configuration logs (Samuel by hand) | Cloud audit poller on `wazuh-1` |
| `kv/hosts/<host>/grafana-push` | Grafana Cloud token, metrics and logs write only, one per host | Alloy on that host |
| `kv/hosts/<host>/wazuh-agent-key` | Wazuh agent key, pre-registered on the manager | Wazuh agent on that host |

### 10. Wave 4 (later, separate approval)

Move bot keys from secret cards to `kv/apps/*`, then remove the plaintext cards from the shared box.

## Never put in OpenBao

Unseal shares, the root token, Cloudflare and Linode emergency owner logins, the Keycloak master-realm admin, the Bitwarden master password. These are break-glass and stay in Bitwarden plus paper.

## Break-glass summary

- Keycloak down: `bao operator generate-root` with 2 shares, work, revoke.
- OpenBao down: apps keep running on their last runtime file. Rebuild VM from OpenTofu, restore newest snapshot, unseal. Target under 2 hours.
- YubiKey lost: unseal with the other two shares, then `bao operator rekey`.
- `bao-1` compromised: `bao operator seal`, rotate every upstream credential in the register at its provider, rebuild from a clean snapshot.

## Report back

When each step's check passes, post in the Security project: the step number, what you checked, and evidence with fingerprints only. Open pull requests against the infra repo for every OpenTofu change.
