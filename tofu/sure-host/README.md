# Sure finance

Issue [#2250](https://github.com/arcforgelabs/platform/issues/2250). Sure runs on
`sure-1`, a dedicated Vultr instance in Sydney with 2 vCPU and 4 GB RAM.
The authorized base plan is US$20 a month before tax. Vultr backups are disabled.

### Capacity before adding workloads

After the full gateway role installs the command and sudo policy, Samuel can
run `sudo -n /usr/local/sbin/platform-sure-capacity` in a hardware-authenticated
production gateway session. It accepts no arguments. The pinned host reports
CPU count, busy percentage over three seconds, 15-minute load multiplied by
100, total and available RAM, swap in use, free Docker filesystem space (all
sizes in MiB), and kernel OOM kills since boot. No finance records are read.
Sample during a sync and at idle. Allow for concurrent workers, upgrades and
database growth. A single idle reading cannot establish sustained headroom.

Cloudflare Access sends visitors to Arc Forge sign-in at
`accounts.arcforge.au` and admits only the designated owner. The tunnel
checks the Access audience on browser and API requests before sending
them to Sure on loopback. Sure handles its native MCP protocol paths as
described below. The origin accepts only gateway SSH over Tailscale.
PostgreSQL and Redis have no published ports.

Sure has a dedicated confidential OIDC client in `tofu/keycloak`. Its
callback is `https://money.arcforge.au/auth/openid_connect/callback`.
The app button says **Sign in with Arc Forge** and starts an authorization
flow in the same realm, so the browser can reuse its Keycloak session.
Local passwords, Sure passkeys, and local registration are disabled.

## Sure MCP

Register `https://money.arcforge.au/mcp` as a Streamable HTTP server in
Codex. Sign in to the Sure dashboard through Arc Forge in the browser
used for the OAuth prompt, then authorise the Codex client. That browser
session belongs to the sole Sure user bound to Arc Forge during activation.
Sure handles discovery, public client registration, code exchange and
refresh, and requires its own `read_write` bearer token on MCP tool
requests. The browser authorisation step at `/oauth/authorize` still
requires the owner-only Cloudflare Access session. Keep the MCP routes
listed explicitly in both Access and tunnel ingress.

In Codex, set `default_tools_approval_mode = "prompt"` for this server
before authenticating. Sure grants MCP read/write access. Codex can
allow individual tools that only read data without a prompt. In sessions
with interactive approvals disabled, Codex blocks tools that require
approval.

Check that unauthenticated `POST /mcp` returns Sure's bearer challenge,
OAuth discovery returns JSON, and the dashboard, `/oauth/authorize` and
the REST API still require Cloudflare Access. Then authorise the owner,
test a read-only tool from Codex, and verify the saved connection works
after restarting the client.

## Personal instance on the existing host

Use the full gateway role on the reviewed main commit. Use
`sudo -n /usr/local/sbin/platform-tofu apply tofu/keycloak FULL_MAIN_SHA --sure-personal-only`
and review the plan for the separate sure-personal client and its default and optional scopes.
Check the existing owner is enabled and verified. Apply that client before
running the attended `sudo -n /usr/local/sbin/platform-keycloak sure-personal FULL_MAIN_SHA`
as Samuel. This operation requires the native session and Staff approval.
The personal service uses loopback port 3001 and a separate Compose project.
It checks the business owner, available memory, disk and business health
before startup. The four container caps total 1280 MiB. Allow additional
host overhead and monitor large imports. Keep AI and demo data off.

For an existing personal installation, run the attended personal activation
to update only the recognised Redbark initializer. The helper recreates the
personal web and worker containers, retaining storage and database, and
restores the old filter on a failed health check. Review the edge plan for
one new personal MCP application and one tunnel change. First installs also
need personal browser Access and DNS. Stop on any VM or business policy change.
Repeat the MCP checks above for each hostname, including browser protection
of authorisation. Use separate Codex registrations and verify account isolation.

Verify personal login and a new empty household before placing the separate
read-only Redbark key in personal settings. The key can list all banks.
The personal importer pins the original ubank and ING Australia accounts in
personal storage. A second ING connection requires that original five-account
pin, two Orange Everyday copies matching both distinct original suffixes and
one distinct Savings Maximiser. Review this shape before the first expanded
sync. Only the original IDs and the saver are admitted. Back up both
.personal-redbark*.sha256 files with storage and the database. A missing
connection or changed admitted IDs will stop sync before pruning. Never
copy the business database or secrets.

If activation fails, check the journal and personal service. A retry checks
the same files and identity and preserves existing volumes. For rollback
remove the personal edge in a reviewed change, stop and disable only
sure-personal.service through an approved host operation and revoke the
personal credentials. Retain all data for reviewed recovery.

## Deployment

Use the installed production gateway and the reviewed apply route. The
Chatwoot host runbook documents the equivalent bucket, state-key,
Cloudflare, Vultr, and Tailscale steps. Use the Sure-specific stack, keys,
tag, and journals in each of those steps. The live plan must contain only
the named resources for the intended step.

1. Install the reviewed gateway source with the encrypted Sure state key.
   From a staff gateway session run
   `sudo -n /usr/local/sbin/platform-order-setup sure-state-bucket FULL_MAIN_SHA`.
   Approve the temporary R2 token mint and revoke using the private Staff
   links the gateway displays in Samuel's enrolled SSH terminal. The job targets only the
   Sure state bucket, applies its saved create plan, then checks for an empty
   targeted plan. Run
   `sudo -n /usr/local/sbin/platform-stack-setup keys sure-host FULL_MAIN_SHA`
   from the same kind of session and approve the listed Cloudflare credential
   steps. Place the dedicated Vultr plan and apply keys on the gateway.
2. Apply the Tailscale policy and place the dedicated join credentials.
   Place the approved owner's address from the private order as
   `TF_VAR_sure_owner_email` in both the plan and apply inputs for
   `sure-host` and `keycloak`. Apply Keycloak's Sure client and scopes.
3. Plan and apply `tofu/sure-host`. First boot sets up SSH and the tunnel.
   Sure starts only after `/etc/sure/oidc.env` is present. Establish the
   gateway's SSH pin for `sure-1`. Compare the Ed25519 public key's
   fingerprint against the Vultr first-boot console. Set
   `platform_sure_ssh_host_key` to the verified public key through reviewed
   gateway inventory and run the role. From Samuel's enrolled workstation,
   run `sudo -n /usr/local/sbin/platform-keycloak sure-activate FULL_MAIN_SHA`
   in the gateway SSH terminal. Verify the Sure target, SHA and journal
   before approving the Staff Keycloak page with the YubiKey. This sends the
   OIDC client secret and verified
   Keycloak subject over that pinned connection to the root-only file.
4. The activation starts `sure.service` and validates loopback health.
   Before the web app starts, it binds the sole
   administrator to that exact Arc Forge issuer and subject. It refuses
   an unexpected existing user, identity, or invitation. OIDC account
   creation stays off from first boot.
5. Verify a fresh browser is sent to Arc Forge before reaching Sure. After
   the Arc Forge sign-in, click **Sign in with Arc Forge** and verify there
   is no second password prompt. Repeat with an existing Arc Forge session.
   Check denial with another identity and
   confirm unauthenticated app and API URLs and the public origin are
   inaccessible. Record the checked source, plan, apply, and login evidence
   in the deployment journal.

`user_data` runs only on first boot. Later application changes require a
reviewed host update, including a database backup before an image upgrade.

## Proof

```sh
tofu init -backend=false -input=false -lockfile=readonly
tofu validate
tofu test
```
