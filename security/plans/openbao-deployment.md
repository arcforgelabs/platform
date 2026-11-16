# OpenBao deployment plan

| Field | Value |
|---|---|
| Status | **Proposal, not approved.** No live system is changed by this plan. |
| Date | 26 Oct 2026 |
| Owner | Samuel (decisions). The implementing agent (build). |
| Handover | [`openbao-handover.md`](openbao-handover.md) |
| Diagram page | https://claude.ai/artifact/DrNbk7NWcAT1sg8xD1JNL3 |
| Related | [Incident 2026-10-24](../incidents/2026-10-24-pwned-by-ark-cf-token.md) |

## Why now

- Cloudflare tokens were reset on 25 Oct 2026 after the 24 Oct leak. New scoped tokens must live somewhere better than "secret cards" on a shared box.
- Infra is moving from Terraform to OpenTofu. OpenTofu can mint provider tokens and write them straight into OpenBao.
- Keycloak is the chosen identity provider. OpenBao can use it for human sign-in with a YubiKey.
- The incident showed four gaps that OpenBao closes: no credential register, plaintext secrets readable by any bot, no read audit, and long-lived wide tokens.

## Shape

```text
upstream authority  ->  OpenTofu (mints, scoped, expiring)  ->  OpenBao KV  ->  OpenBao Agent on each host  ->  /etc/arcforge/secrets/*.env (0600)  ->  app
(Cloudflare, Linode, B2)                                         (machine source)                                 (runtime store)
human vault (Bitwarden + paper): break-glass only, never read by automation
```

## 1. Where OpenBao runs

**Recommendation: one new small Linode VM, `bao-1`, on the tailnet only.**

- Size: Linode 2 GB shared (1 CPU, 50 GB disk). OpenBao with Raft storage needs little.
- Region: same as the gateway, so tailnet latency stays low.
- Storage: integrated Raft, one node. Raft lets us add nodes 2 and 3 later with no migration.
- Network: Linode Cloud Firewall drops **all** inbound public traffic. The listener binds to the Tailscale address only (`100.x.y.z:8200`). Tailscale ACL allows port 8200 from the gateway, prod-forge-work and admin devices, and from nothing else.
- TLS: `tailscale cert bao-1.<tailnet>.ts.net`, renewed by a systemd timer.
- OS: Debian 13, unattended security upgrades, swap off, `disable_mlock = false`, core dumps off.
- No agent bots, no shells for bots, no other services on this box. Monitoring agents are allowed: Grafana Alloy and a Wazuh agent with active response off and remote commands off.
- On `bao-1` only, the Grafana push token and Wazuh agent key are hand-placed runtime files (root, `0600`), not read from OpenBao, so monitoring works while sealed.

Why not the gateway: the gateway runs agents and holds the org key. The incident proved that any process on a shared box can read any plaintext secret there. OpenBao must not share a box with agent shells. Why not prod-forge-work: same reason, and it is a workload box.

Why not a managed service (HCP Vault and similar): cost, and OpenBao is the open-source path Samuel picked.

Keycloak placement is decided: the staff Keycloak is its own small host on the tailnet. Do not co-locate it with `bao-1`, so one box loss does not take both. OpenBao must **not** depend on Keycloak to start or to be unsealed. Keycloak must not depend on OpenBao to start (its database password stays in its own runtime store, synced once).

## 2. Unseal

**Recommendation: Shamir unseal keys, 2 of 3, each share PGP-encrypted to a YubiKey at init.**

```text
bao operator init -key-shares=3 -key-threshold=2 \
  -pgp-keys="yubikey-a.asc,yubikey-b.asc,paper-offline.asc" \
  -root-token-pgp-key="yubikey-a.asc"
```

| Share | Holder | Where |
|---|---|---|
| 1 | YubiKey A (daily key) | Samuel |
| 2 | YubiKey B (backup key) | Safe at home |
| 3 | Offline PGP key on paper (printed private key, passphrase in Bitwarden) | Second location (bank box or trusted person) |

- After a reboot, OpenBao starts sealed. Samuel runs `bao operator unseal` twice, with two YubiKey touches (decrypt share with `gpg --decrypt`).
- Apps do **not** stop when OpenBao is sealed. They read the runtime file that the agent wrote last. Only new fetches and rotations wait.
- The initial root token is used once to set up auth and policies, then revoked. A new root token is only made with `bao operator generate-root` and the unseal shares.
- Expected reboots: kernel updates, about one a month. Manual unseal is acceptable at that rate.

Rejected for now:

- Cloud KMS auto-unseal (AWS KMS, Google Cloud KMS): adds a new cloud account and a long-lived credential on the box. A thief with the box disk and that credential can unseal.
- Transit auto-unseal: needs a second OpenBao that itself needs unsealing. Worth it only with three or more clusters.
- Revisit when we go to three nodes, or if manual unseal causes real outages.

## 3. Sign-in

### Humans: Keycloak OIDC with a YubiKey

- Uses the **staff Keycloak** (separate from the customer Keycloak engine, reachable only over Tailscale, not hosted on the boxes it guards). Same instance as Linode SSO; see `runbooks/linode-sso-keycloak.md` (PR #14).
- Realm `staff`, confidential client `openbao`.
- Client authentication flow override: flow `openbao-browser`, a copy of `linode-browser`: no Cookie step, WebAuthn passwordless (YubiKey AAGUIDs only, user verification required). Each sign-in needs a fresh touch.
- Redirect URIs: `https://bao-1.<tailnet>.ts.net:8200/ui/vault/auth/oidc/oidc/callback` and `http://localhost:8250/oidc/callback` (CLI).
- Mapper: `groups` claim. Keycloak groups `bao-admins`, `bao-operators`, `bao-readers` map to OpenBao external groups with the same names.
- OpenBao role `default`: `token_ttl=1h`, `token_max_ttl=8h`, `bound_audiences=openbao`, `oidc_scopes=openid,profile,groups`.
- Client secret for the `openbao` client lives in OpenBao config only (written once by OpenTofu), and in Keycloak.

| Group | Can do |
|---|---|
| `bao-admins` | Policies, auth mounts, audit devices, all KV. Samuel only. |
| `bao-operators` | Read and write KV under `kv/apps/*` and `kv/hosts/*`. No `kv/infra/*minter*`. |
| `bao-readers` | List and read metadata. No secret values. |

### Machines: one identity per host, per job

- **Hosts (gateway, prod-forge-work, later others):** AppRole, one role per host and job, for example `gateway-dns`, `forge-litestream`. `secret_id_bound_cidrs` and `token_bound_cidrs` set to that host's Tailscale address. `token_ttl=20m`, renewable. Read-only policy on that host's paths.
- **OpenBao Agent** on each host: auto-auth with AppRole, templates render `/etc/arcforge/secrets/<name>.env` (root, `0600`), then restart or reload the unit. The `secret_id` is delivered once, response-wrapped, with a 10 minute TTL.
- **GitHub Actions (OpenTofu plan and apply):** JWT auth with `https://token.actions.githubusercontent.com`. Bound claims: `repository`, `ref=refs/heads/main`, `environment=production` for apply. Plan role reads only; apply role can read minter tokens and write KV.
- **OpenTofu state encryption:** OpenTofu native state encryption with the `openbao` key provider (transit engine key `tofu-state`). The state holds minted token values, so it must be encrypted.

## 4. Secrets that move first

Rule: every secret has one stable name, one consumer, an expiry where the provider allows it, and register metadata (below). Automation never reads Bitwarden.

| Wave | Path | What | Minted by | Consumer and runtime file | Expiry |
|---|---|---|---|---|---|
| 1 | `kv/infra/cloudflare/minter` | Cloudflare account token with API Tokens Write and the narrow read rights the stacks need. **Replaces `arc-forge-master`.** | Samuel, once, by hand | OpenTofu apply job only | 90 days |
| 1 | `kv/hosts/gateway/cloudflare-dns` | DNS Edit on the needed zones only | OpenTofu `cloudflare_api_token` | gateway, `arc-forge-dns-automation`, `/etc/arcforge/secrets/cloudflare.env` | 90 days |
| 2 | `kv/hosts/<host>/r2-litestream` | R2 access key for one bucket, Object Read and Write | OpenTofu (R2 token; access key id = token id, secret = SHA-256 of token value) | litestream on that host | 90 days |
| 2 | `kv/hosts/<host>/r2-openclaw-backup` | R2 access key for OpenClaw backups (Arc, Gandalf, Wit) | OpenTofu | OpenClaw backup job | 90 days |
| 2 | `kv/hosts/bao-1/b2-snapshots` | Backblaze B2 application key, one bucket, `writeFiles` and `listFiles` only, no `deleteFiles` | OpenTofu `b2_application_key` | OpenBao snapshot timer | 90 days |
| 3 | `kv/infra/linode/tofu` | Linode personal access token for OpenTofu, scoped to Linodes, Firewalls, Domains, Object Storage | Samuel, once (Linode cannot mint scoped tokens from a token with less scope) | OpenTofu apply job | 90 days |
| 3 | `kv/hosts/wazuh-1/linode-events` | Linode read-only token for `/account/events` and `/account/logins` | OpenTofu `linode_token` | Cloud audit poller on `wazuh-1` | 90 days |
| 3 | `kv/hosts/wazuh-1/cloudflare-audit` | Cloudflare token, audit log read only | OpenTofu with the new minter | Cloud audit poller on `wazuh-1` | 90 days |
| 3 | `kv/hosts/wazuh-1/tailscale-audit` | Tailscale API key for configuration logs | Samuel by hand | Cloud audit poller on `wazuh-1` | 90 days |
| 3 | `kv/hosts/<host>/grafana-push` | Grafana Cloud access policy token, metrics write and logs write only, one per host | OpenTofu | Alloy on that host | 90 days |
| 3 | `kv/hosts/<host>/wazuh-agent-key` | Wazuh agent key, pre-registered on the manager | Wazuh manager | Wazuh agent on that host | none |
| 4 | `kv/apps/*` | Bot and app keys now held in secret cards | Owners | Each bot's runtime file | per provider |

**Pilot:** gateway DNS automation. It is broken since 25 Oct, so a failed pilot breaks nothing new.

**Stays out of OpenBao:** unseal shares, OpenBao recovery material, Cloudflare and Linode emergency owner logins, Keycloak master-realm admin, Bitwarden master password. These are break-glass and live in Bitwarden plus paper.

### Credential register (incident gap 1)

Every KV v2 secret carries `custom_metadata`:

```text
provider, token_name, token_id, scope, consumer, runtime_path, expires_at,
revoke_url, fingerprint (first 16 hex of SHA-256), minted_by
```

A query over metadata answers "what is this value, who uses it, how do I kill it" in seconds. The fingerprint lets a leaked value be matched without storing it anywhere else.

## 5. Backups, audit and alerts

- **Raft snapshots:** systemd timer, hourly, `bao operator raft snapshot save`. Token from an AppRole with only `read` on `sys/storage/raft/snapshot`.
- **Encrypt then ship:** `age` encrypt to two recipients (YubiKey via `age-plugin-yubikey`, offline paper key), upload to a Backblaze B2 bucket with Object Lock (compliance mode, 30 days). B2 is a different provider from Cloudflare, so a Cloudflare compromise cannot touch the backups. Keep 48 hourly, 30 daily, 12 monthly.
- A snapshot can only be used with the unseal shares. A stolen snapshot alone gives nothing.
- **Restore test:** monthly, into a throwaway VM, unseal, read one canary secret, destroy VM. Record the result.
- **Linode Backups** on `bao-1` as a second layer (disk image; data stays encrypted by the barrier).
- **Audit devices:** two, so OpenBao keeps serving if one fails. `file` at `/var/log/openbao/audit.log` and `socket` or `syslog`. Ship to Grafana Cloud Loki with Alloy. Values are HMAC-hashed. Every read is logged (incident gap 6).
- **Alerts (Grafana):** root token made or used; policy or auth mount changed; seal or unseal; audit device failure; more than 10 failed logins in 5 minutes; a minter secret read outside an OpenTofu apply run; snapshot older than 2 hours; any secret with `expires_at` within 14 days.

## 6. Break-glass

| Event | What still works | Steps |
|---|---|---|
| Keycloak down | Apps (runtime files). Machine auth (AppRole, JWT). | `bao operator generate-root` with 2 YubiKey shares, do the work, revoke the root token. Alert fires; record why. |
| OpenBao sealed or VM down | Apps (runtime files). | Unseal with 2 shares. If the VM is lost: new VM from OpenTofu, restore latest snapshot from B2, unseal. Target under 2 hours. |
| One YubiKey lost | Unseal with the other 2 shares. | `bao operator rekey` with a new PGP key set. Revoke the lost key's PGP subkey. |
| `bao-1` compromised | Upstream consoles (emergency logins in Bitwarden). | `bao operator seal`. Rotate every upstream credential from the register at its provider, newest scope first (minters, then hosts). Rebuild from OpenTofu and a snapshot taken before the compromise. |
| Leaked value seen | Everything. | Fingerprint, look up in register, revoke at the provider, re-mint with OpenTofu, agents pick it up. |

Revoking OpenBao access stops future fetches only. To stop a running app, rotate at the upstream authority.

## 7. Build order

Each step ends with a check. Steps marked **gate** need Samuel's yes.

1. **gate** Samuel approves this plan and the open decisions below.
2. OpenTofu stack `infra/openbao`: Linode VM, Cloud Firewall (no inbound), Tailscale join, cloud-init installs OpenBao (pinned version) and systemd unit. Check: `bao status` from gateway over tailnet; port 8200 closed from the internet.
3. **gate** Init ceremony with Samuel present: 3 shares, 2 threshold, PGP to YubiKeys. Check: unseal with 2 shares; root token decrypts.
4. Audit devices, Raft snapshot timer, B2 Object Lock bucket. Check: one snapshot lands, one restore test passes.
5. OpenTofu stack `infra/openbao-config` (provider `vault` pointed at OpenBao): policies, KV v2 at `kv/`, transit `tofu-state`, AppRole and JWT mounts. Check: plan role cannot read minter path.
6. Keycloak OIDC (when the staff Keycloak is live): client `openbao` in realm `staff`, groups, flow `openbao-browser`. Check: Samuel logs in with YubiKey; non-admin cannot write policies. Revoke initial root token.
7. **gate** Samuel mints the new Cloudflare minter token by hand into `kv/infra/cloudflare/minter`. Then delete `arc-forge-master`.
8. Pilot: OpenTofu mints gateway DNS token into KV; OpenBao Agent on gateway renders `cloudflare.env`. Check: DNS automation runs; audit log shows the read.
9. Wave 2 (R2 litestream, OpenClaw backups, B2), then wave 3 (Linode). Check each consumer is healthy on the new value, then revoke the old one.
10. Wave 4: move secret cards to `kv/apps/*`; remove plaintext cards from the shared box.

## Decisions for Samuel

1. Dedicated VM `bao-1` (recommended) or run on the gateway for now.
2. Manual Shamir 2-of-3 with YubiKeys (recommended) or cloud KMS auto-unseal.
3. Who holds share 3 (paper key) and where.
4. Backup target B2 with Object Lock (recommended) or R2.
5. Whether OpenBao waits for the staff Keycloak (recommended: no, build steps 2 to 5 now, add OIDC in step 6).
