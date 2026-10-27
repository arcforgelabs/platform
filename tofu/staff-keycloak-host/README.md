# staff-keycloak-host

The box for the staff Keycloak (platform#182): one Keycloak, alone on its own
Vultr instance. It guards Linode Cloud Manager sign-in, so it is **not** in
the Linode account. It is not the OpenBao host. Vultr Sydney (`syd`), Regular
Cloud Compute 1 vCPU / 2 GB (`vc2-1c-2gb`), US$10 a month, plus about US$2 for
Vultr daily backups.

```text
operator browser on the tailnet ──https :8443──> prod-staff-keycloak (tag:staff-keycloak)
prod-forge-gateway (tag:gateway) ──ssh :22 (build window only), admin API :8443 (15-minute token)──> prod-staff-keycloak
internet ──X──> Vultr firewall group (no rule) ──X──> nftables (tailscale0 only)
```

| Resource | What it is |
|---|---|
| `vultr_instance.keycloak` | Ubuntu 26.04 LTS, no IPv6, Vultr daily backups, `prevent_destroy` |
| `vultr_firewall_group.keycloak` | No rule, so Vultr drops all inbound traffic. Attached at create time |
| `tailscale_tailnet_key.join` | Single use, pre-approved, `tag:staff-keycloak`, one hour |

## What first boot does

`cloud-init.yaml.tftpl` does everything; there is no Ansible role.

1. nftables: accept only loopback, replies, Tailscale's UDP port, and on
   `tailscale0` only tcp 22 and 8443. Port 9000 (health, metrics) and 5432
   stay local.
   Metrics include per-realm, per-client user event counts (never tagged
   by user) and request-time buckets at 250 ms (platform#185).
2. Tailscale, after the apt key fingerprint check, as `tag:staff-keycloak`.
   **No `--ssh`**: Tailscale SSH stays off (security#11). The gateway uses
   normal sshd with its deploy key, on the tailnet only, and the key carries
   an OpenSSH `expiry-time` of `gateway_ssh_window_hours` (2) after the plan.
   After that, the only way onto the host is the Vultr console.
3. Stops if the tailnet name is not `prod-staff-keycloak.tail652898.ts.net`.
   That name is the WebAuthn relying party ID: every YubiKey is bound to it.
4. `tailscale cert` for that name (needs tailnet HTTPS, set by an Owner in the console).
   A daily timer renews it; Keycloak reloads it every hour.
5. PostgreSQL 18 on 127.0.0.1. Boot secrets made on the host, in
   `/etc/staff-keycloak/keycloak.env` (root 0600): the database password and
   the bootstrap admin client `platform-tofu`. Keycloak starts without
   OpenBao.
6. Keycloak 26.8.1 (pinned by digest) in Podman (Quadlet), bound to the
   tailnet address only (`KC_HTTP_HOST`). The Yubico FIDO attestation
   certificates in `yubico-fido-roots.pem` are its trust store, so a key must
   prove it is a YubiKey 5 to register.
7. A nightly `pg_dump` (kept 14 days) before the Vultr backup window.

## Before the first apply

| # | Who | What |
|---|---|---|
| 1 | Agent | Merge-ready PR: `tofu/tailscale` (tag, grants, HTTPS), `tofu/bootstrap` (two state buckets) |
| 2 | **Samuel** | Merge it. The tailnet change applies on merge |
| 3 | Agent | Apply `tofu/bootstrap` on the gateway; `platform-tofu new-state-key` for both stacks; mint R2 keys |
| 4 | **Samuel** | Vultr console: sub-user `platform-tofu` with "Manage Servers" and "Manage Firewall" only, API key limited to the gateway's two addresses. Tailscale console: OAuth client, scope `auth_keys`, tag `tag:staff-keycloak` |
| 5 | Agent | Place both keys into `apply/staff-keycloak-host.env` on the gateway (`sudo place-key`, from stdin). A role run makes `/root/.ssh/staff-keycloak-deploy` and sets `TF_VAR_gateway_ssh_public_key` (`platform_deploy_keys`) |
| 6 | **Samuel** | Go for the apply (decision card). Then the agent applies and writes a Deploy record. The 2-hour SSH window starts at the plan |
| 7 | Agent | Inside the window: first realm apply and `sudo staff-keycloak-lock-down` (`tofu/staff-keycloak` README, Apply) |
| 8 | **Samuel** | Delete the Vultr API key (Vultr console, identity@ + YubiKey) and the Tailscale OAuth client (Tailscale console). The agent removes both from `apply/staff-keycloak-host.env`. A later host change needs a new key from Samuel first |

Credentials (names only, root 0600 on prod-forge-gateway in
`/etc/arcforge/secrets/platform/apply/`): `staff-keycloak-host.env` holds
`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `VULTR_API_KEY`,
`TAILSCALE_OAUTH_CLIENT_ID`, `TAILSCALE_OAUTH_CLIENT_SECRET`. The state holds
the join key, so the class is `main`.

## Who guards Vultr

This box has its own Vultr account under a dedicated email, used for nothing
else (proposed, waits on Samuel's card). Not a second organisation under the
same login: then one login would still reach both. Customer boxes, Wazuh and
the work gateway are in the main Vultr account, so none of its users or API
keys can reach this disk. AWS does the same: identity and security sit in
their own accounts, away from the workloads. The dedicated email is its own
Workspace mailbox with its own YubiKey sign-in, never an alias: a password
reset mail is a way in.

Whoever can sign in to that Vultr account can snapshot this disk, and the disk
holds the realm's SAML signing key. So Vultr access is as strong as root on
every Linode, and it needs the same YubiKey:

- The Vultr owner signs in with email, password and two YubiKeys (Vultr
  two-factor, FIDO2/WebAuthn). Not with Google or GitHub: then Vultr leaves
  two-factor to that provider.
- Vultr backup codes stay offline with Samuel.
- Vultr two-factor does not cover API keys. The `platform-tofu` key is
  limited to the gateway's addresses (both default "Any" entries off).
- Vultr does not sign in through this Keycloak: an outage would then lock
  out both.
- The root password Vultr shows is locked at first boot (`passwd -l root`).

## Way back

Nothing depends on this host until Linode step D. Before that, remove
`prevent_destroy` in a pull request and `destroy`. After step D, set Linode
`enforce` false first (from an emergency user), then destroy.

## Risks

- If this host or Tailscale is down, nobody signs in to Linode except the
  emergency users.
- Whoever has root here, or a master admin token, can reach root on every
  Linode. Treat both as root of the platform. After the build, prod-forge-gateway
  holds neither: no SSH key (expired and shredded), no admin client (deleted),
  no Vultr or Tailscale key for this host (deleted). A hacked gateway can at
  most ask a master admin to approve a device code: never approve one you did
  not start.
- The host name is in the public Certificate Transparency logs (one name).

## Break glass

The Vultr console (identity@ + YubiKey) is the only way onto the host. To get
a new admin when no master admin can sign in: run Keycloak's `kc.sh
bootstrap-admin user` there (same database settings as the service), then
enrol a passkey and delete the temporary admin.

## Paper recovery (later)

Paper recovery is printed later, once an offsite place exists (platform#215,
step 6.2). Adding it needs no reinstall and no change to this stack:

- Keycloak gets no recovery codes. Every sign-in stays a YubiKey passkey, so
  there is nothing on this host to print.
- The way in without a YubiKey is the Vultr console. Its paper is the
  identity@ Google and Vultr backup codes, printed with the other cloud-app
  codes. Deferring them is safe while making them needs a sign-in with a
  YubiKey. Before the build, check that neither account already has unused
  backup codes or a weaker sign-in; if one does, handle it then (#215). Vultr shows its codes once, when
  they are made, so make and print them in the same sitting.
- This stack's state passphrase is a SOPS file. The repository paper key
  (`.sops.yaml`, platform#12) is added to it by `sops updatekeys`, with every
  other SOPS file.
- Until then, losing all three YubiKeys means a rebuild from this code. Samuel
  accepts that risk (26 Oct 2026).
