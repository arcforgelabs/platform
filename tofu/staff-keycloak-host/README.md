# staff-keycloak-host

The box for the staff Keycloak (platform#182): one Keycloak, alone in its own
Google Cloud project. It guards Linode Cloud Manager sign-in, so it is **not**
in the Linode account. It is not the OpenBao host. Google Cloud Sydney
(`australia-southeast1-b`), `e2-small` (2 shared vCPU, 2 GB), a 20 GB disk,
daily snapshots kept 14 days. About US$17 to 20 a month for the machine
(estimate, not read from Google's Sydney price list) plus the disk, the
outbound IPv4 address and snapshots.

It moved from Vultr on 27 Oct 2026 (Samuel, #182): Vultr closed the identity
account, and the main Vultr account would give other service users a path to
this disk (#385).

```text
operator browser on the tailnet ──https :8443──> prod-staff-keycloak (tag:staff-keycloak)
prod-forge-gateway (tag:gateway) ──ssh :22 (build window only), admin API :8443 (15-minute token)──> prod-staff-keycloak
internet ──X──> own network, no ingress rule ──X──> nftables (tailscale0 only)
```

| Resource | What it is |
|---|---|
| `google_compute_instance.keycloak` | Ubuntu 26.04 LTS, Shielded VM, no service account, no IPv6, `prevent_destroy = true` (set again after the 2 Nov 2026 rebuild, #385) |
| `google_compute_network.keycloak` and its subnetwork | Its own network with no firewall rule, so Google's implied rules drop all ingress. Not `default`, which allows SSH from the internet |
| `google_compute_resource_policy.daily` | Daily disk snapshot in Sydney, kept 14 days |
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
   After that, the only way onto the host is identity@ in the Google Cloud
   console (Break glass).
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
7. A nightly `pg_dump` (kept 14 days) before the daily snapshot.
8. The Arc Forge theme JAR from the console release `keycloak_theme_release`,
   checked against `keycloak_theme_sha256`, in `/etc/staff-keycloak/providers`
   (mounted read-only). It holds the sign-in email theme `arcforge`
   (platform#575). The host has had it only since the build after
   2 Nov 2026; the running host (built 2 Nov 2026) does not. After a rebuild,
   set `email_theme = "arcforge"` on the staff realms in `tofu/staff-keycloak`.

## Before the first apply

| # | Who | What |
|---|---|---|
| 1 | Agent | Merge-ready PR: `tofu/tailscale` (tag, grants, HTTPS), `tofu/bootstrap` (two state buckets) |
| 2 | **Samuel** | Merge it. The tailnet change applies on merge |
| 3 | Agent | `platform-tofu new-state-key` for both stacks; mint R2 keys (done 27 Oct, Deploy #385) |
| 4 | **Samuel** | Sign in to Google Cloud as identity@ (YubiKey) and pick the billing account. On workstation-01, `gcloud auth login` as identity@ (YubiKey), in its own folder (`CLOUDSDK_CONFIG=~/.config/gcloud-identity`). The agent runs `scripts/gcp/staff-keycloak-project` there: the project, the Compute API, and two service accounts (`staff-keycloak-tofu` builds, `staff-keycloak-plan` only reads) that only identity@ may impersonate |
| 5 | Agent and **Samuel** | A role run makes `/root/.ssh/staff-keycloak-deploy` and sets `TF_VAR_gateway_ssh_public_key` (`platform_deploy_keys`). Samuel places separate Tailscale clients in plan and apply, as below. The apply client `platform-gateway-joinkeys-20261027` (scope `auth_keys`) is already recorded in `apply/staff-keycloak-host.env` (#231) |
| 6 | **Samuel** | Go for the apply. Then the agent runs `scripts/gcp/place-token` on workstation-01: a one-hour token for the plan, then one for the apply, each into its env file. The 2-hour SSH window starts at the plan |
| 7 | Agent | Inside the window: first realm apply and `sudo staff-keycloak-lock-down` (`tofu/staff-keycloak` README, Apply) |
| 8 | Agent | Remove `TF_VAR_google_access_token` from both env files (`sudo place-key --remove`); the tokens die within the hour anyway. On workstation-01, `gcloud auth revoke identity@arcforge.au` in identity@'s gcloud folder, so no Google sign-in is left there. A later host change needs identity@ to sign in again |

## Tailscale credentials for plan and apply

`platform-tofu plan` reads only `plan/staff-keycloak-host.env`.
It does not read the apply file. Both files need
`TAILSCALE_OAUTH_CLIENT_ID` and `TAILSCALE_OAUTH_CLIENT_SECRET`.
The apply-only setup left plan without these values (arcforgelabs/platform#385).
The Google token refresh does not place Tailscale credentials.

| File under `/etc/arcforge/secrets/platform/` | Client scope | Purpose |
|---|---|---|
| `plan/staff-keycloak-host.env` | `auth_keys:read` only | Read the existing join key during refresh |
| `apply/staff-keycloak-host.env` | `auth_keys`, with optional `auth_keys:read` | Create the join key for `tag:staff-keycloak` |

Use a separate read client for plan. Do not copy the apply client into plan.
The [provider's refresh code](https://github.com/tailscale/terraform-provider-tailscale/blob/v0.29.2/tailscale/resource_tailnet_key.go#L217)
reads the key. Tailscale's [scope table](https://tailscale.com/docs/reference/trust-credentials#scopes)
assigns that call to `auth_keys:read`.

The rebuild stays paused. Before an agent creates or places the read client,
Samuel must type: `Go: create the staff Keycloak plan client with auth_keys:read, place it, and re-plan only.`
This go does not permit apply or device deletion.

On workstation-01, from the repository root with this fix:

1. In [Trust credentials](https://login.tailscale.com/admin/settings/oauth),
   create `platform-staff-keycloak-host-plan` with only Auth Keys **Read** (`auth_keys:read`).
   Click **Copy** beside its secret. Do not paste it.
2. Place it in the existing plan file:

   ```bash
   scripts/tailscale/place-oauth-client --stack staff-keycloak-host --copied plan
   ```

   The helper checks the granted scopes on the gateway before it writes.
   It keeps the other values and clears the clipboard after success.
   It refuses a missing file or an existing Tailscale client. Keep the scope check enabled.
3. Keep the existing apply client. Only if the apply file lacks it,
   copy the approved `auth_keys` client's secret, then run:

   ```bash
   scripts/tailscale/place-oauth-client --stack staff-keycloak-host --copied apply
   ```

   The apply client must permit `tag:staff-keycloak`.
   The helper checks scopes; check the tag in the console.
4. If the Google plan token expired, refresh it on workstation-01:

   ```bash
   CLOUDSDK_CONFIG="$HOME/.config/gcloud-identity" scripts/gcp/place-token plan
   ```

   identity@ must still be signed in through its YubiKey.
5. On prod-forge-gateway, use the existing copy of merged main with #456:

   ```bash
   cd ~/platform
   sudo platform-tofu plan tofu/staff-keycloak-host
   ```

Record the result in [arcforgelabs/platform#385](https://github.com/arcforgelabs/platform/issues/385).
Stop after plan. A rebuild needs separate approval and a Deploy record.

Credentials (names only, root 0600 on prod-forge-gateway in
`/etc/arcforge/secrets/platform/plan/` and `apply/`): each `staff-keycloak-host.env` holds
`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `TF_VAR_google_access_token`
(one hour, only during a build), `TAILSCALE_OAUTH_CLIENT_ID`,
`TAILSCALE_OAUTH_CLIENT_SECRET`. The state holds
the join key, so the class is `main`.

## Who guards Google Cloud

The box has its own project, `arcforge-staff-keycloak`, with identity@ as its
only owner. identity@ is the Tier 0 Workspace account: YubiKey only, one-hour
sessions. Whoever can act as an owner of this project can snapshot the disk,
and the disk holds the realm's SAML signing key. So this project is as strong
as root on every Linode, and it needs the same YubiKey:

- No service-account key exists. The gateway gets a one-hour access token for
  one service account, minted by identity@ on workstation-01
  (`gcloud auth print-access-token --impersonate-service-account`). After the
  build, nothing on the gateway can reach this project.
- `staff-keycloak-tofu` holds only Compute Instance Admin, Compute Network
  Admin and Compute Storage Admin on this project. `staff-keycloak-plan`
  holds Compute Viewer. Only identity@ holds Service Account Token Creator.
- The instance runs with no service account, so the host cannot call Google.
- Project-wide SSH keys and OS Login are off, and sshd allows root only.
- Google does not sign in through this Keycloak: an outage would then lock out
  both.
- identity@ also signs in breakglass-1 on Linode, so this adds no new account
  to guard.

## Restore drill

`drill.tf` (platform#599, step 1) proves the database comes back from a disk
snapshot, with no door into the live host. Operators have no root shell on the
gateway, so the switch is `restore_drill` in `drill.auto.tfvars`, changed by
pull request. With Samuel's go and a Deploy record:

1. Merge a pull request that sets `restore_drill = true`.
2. On workstation-01, `scripts/gcp/place-token apply` (identity@, YubiKey).
3. On the gateway, from `~/platform` at that merge commit:
   `sudo platform-tofu apply tofu/staff-keycloak-host`. The plan must add only
   the drill snapshot, disk and machine. It makes a fresh snapshot of the live
   disk, a disk from it, and a scratch machine with no public address. The
   network has no NAT, so the copy reaches nothing. Its first boot stops
   Tailscale and Keycloak, then prints counts only (people and credentials per
   realm, key providers, newest nightly dump) to serial port 1.
4. About five minutes later, on workstation-01: `scripts/gcp/drill-report`
   (read-only, as `staff-keycloak-plan`). Pass:
   `result PASS: <n> staff passkeys restored`.
5. Merge a pull request that sets `restore_drill = false`, then run the same
   apply. The plan must destroy only the three drill resources. It removes them
   the same hour: the copy holds the realm's private signing keys.

## Way back

For the rebuild after #425 (platform#385), no realm data is on the failed host.
With Samuel's go and a Deploy record:

1. Delete the old `prod-staff-keycloak` device in the [Tailscale console](https://login.tailscale.com/admin/machines).
   Otherwise, first boot stops: the name must be `prod-staff-keycloak.tail652898.ts.net`.
2. Change `local.build` in `main.tf` for each rebuild.
3. Apply this stack. The changed join key replaces the instance with the current first-boot code.
4. After a successful rebuild, set `prevent_destroy = true` in a follow-up pull request.

Nothing depends on this host until Linode step D. Before that, set
`prevent_destroy = false` in a pull request if needed. Then `destroy` the stack.
After step D, set Linode
`enforce` false first (from an emergency user), then destroy.

## Risks

- If this host or Tailscale is down, nobody signs in to Linode except the
  emergency users.
- Whoever has root here, or a master admin token, can reach root on every
  Linode. Treat both as root of the platform. After the build, prod-forge-gateway
  holds neither: no SSH key (expired and shredded), no admin client (deleted),
  no Google token for this project (one hour, then removed). A hacked gateway can at
  most ask a master admin to approve a device code: never approve one you did
  not start.
- The host name is in the public Certificate Transparency logs (one name).

## Break glass

identity@ in the Google Cloud console (YubiKey) is the only way onto the host.
To get a new admin when no master admin can sign in: set a one-off
`startup-script` in the instance metadata that runs Keycloak's `kc.sh
bootstrap-admin user` (same database settings as the service), reset the
instance, then enrol a passkey, delete the temporary admin and remove the
script. A Deploy record names each step.

## Paper recovery (later)

Paper recovery is printed later, once an offsite place exists (platform#215,
step 6.2). Adding it needs no reinstall and no change to this stack:

- Keycloak gets no recovery codes. Every sign-in stays a YubiKey passkey, so
  there is nothing on this host to print.
- The way in without a YubiKey is identity@ in the Google Cloud console. Its
  paper is the identity@ Google backup codes, printed with the other
  cloud-app codes. Deferring them is safe while making them needs a sign-in
  with a YubiKey. Before the build, check that identity@ has no unused backup
  codes or weaker sign-in; if it does, handle it then (#215).
- This stack's state passphrase is a SOPS file. The repository paper key
  (`.sops.yaml`, platform#12) is added to it by `sops updatekeys`, with every
  other SOPS file.
- Until then, losing all three YubiKeys means a rebuild from this code. Samuel
  accepts that risk (26 Oct 2026).
