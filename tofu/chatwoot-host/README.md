# chatwoot-host

`chatwoot-1` is the Arc Forge support desk: Chatwoot Community edition on
its own Vultr box in Sydney. It is Citadel step 5. Samuel picked "Chatwoot on
our own box, Community edition" on 23 November 2026, and then chose "Yes,
build it" on the card "Approve the Chatwoot support box at about US$24 a
month?". The box is Vultr Regular Cloud Compute, 2 vCPU and 4 GB (about
US$20 a month), with daily backups (about US$4 a month).

```text
staff browser
   |  https://support.arcforge.au
   v
Cloudflare Access  "Chatwoot support desk"
   |  Arc Forge sign-in, members of the Arc Forge account (c235hc) only
   v
tunnel chatwoot-1  (cloudflared checks the Access token again)
   v
chatwoot-1   no inbound port
   rails    127.0.0.1:3000   --+
   sidekiq                     +-- Docker Compose, images by digest
   postgres (pgvector)  no port|
   redis                no port+
   sshd     tailscale0:22 only  <-- prod-forge-gateway (tag:gateway)
```

## Who gets in

| Wall | Where |
|---|---|
| Only members of the Arc Forge account: its Owners (staff admins) and its `staff/support` group (Support), the same people as the console's Citadel staff check. A customer is never a member of that account | Access policy `staff`, `edge.tf` |
| The tunnel refuses a request with no valid Access token for this app, so the tunnel is no way around Access | tunnel ingress `origin_request.access`, `edge.tf` |
| Chatwoot then asks for its own agent sign-in. Self sign-up is off | `ENABLE_ACCOUNT_SIGNUP=false`, first boot |
| No inbound port: the Vultr firewall group has no rule, and the host firewall drops all new inbound traffic except SSH from the tailnet | `main.tf`, first-boot `nftables.conf` |
| Only the gateway reaches SSH (tag:chatwoot), with its own deploy key. Tailscale SSH is off | `tofu/tailscale/policy.hujson`, gateway-runner `platform_deploy_keys` |
| A container cannot read the metadata service (it holds the user data with the tunnel token), the tailnet or a private network | first-boot `nftables.conf` |

The tunnel token is in the instance user data, as ci-runner's App key is.
Whoever holds the token can run a second connector and see staff traffic
after Access. Every Vultr key of the account that may view servers can read
the user data; each such key works only from the gateway's address. A
rebuild (`local.build`) makes a new tunnel, and so a new token.

The public chat widget paths (`/widget`, `/packs`, `/cable`,
`/api/v1/widget`) are not open yet. Citadel step 6 opens them for the
console chat panel, with the account link (identity check). Until then every
path needs a staff sign-in.

## First boot

`cloud-init.yaml.tftpl` runs once. It locks the root password, starts the
host firewall, installs Tailscale (pinned) and cloudflared from their
package repositories (each key checked by fingerprint), joins the tailnet
as `tag:chatwoot`, and installs Docker from Ubuntu. Then it makes
Chatwoot's secrets with `openssl rand` into root-only files in
`/etc/chatwoot`, prepares the database (`rails db:chatwoot_prepare`) and
starts Chatwoot and the tunnel.

The first person to open `https://support.arcforge.au` (only staff can)
sees Chatwoot's "create the first admin" page, so Samuel opens it right
after the apply and makes that admin, and then each staff agent in
Chatwoot. Mail (agent invites, password reset)
comes later with Amazon SES. Until then an admin sets each agent password
in Chatwoot's super admin page.

The script stays at `/usr/local/sbin/chatwoot-firstboot`, and it removes
the two secrets from `/run` when it ends, also on a failure. A failure
before the tailnet join needs a rebuild. After the join, the gateway can
run the script again over SSH; it skips the join, and it needs
`/etc/cloudflared/token` in place (else the rebuild).

Updates: Ubuntu security updates come by themselves. Tailscale, cloudflared
and the Chatwoot images move by pull request and an operator job on the
gateway (to come with Citadel step 6); cloudflared runs with
`--no-autoupdate`.

## Keys

| Key | Where | Register row |
|---|---|---|
| State passphrase and R2 state keys, Cloudflare plan and apply tokens | `secrets/tofu-state/chatwoot-host.sops.yaml`, `plan/` and `apply/chatwoot-host.env` | `chatwoot-host-stack` |
| Vultr `svc-chatwoot-host-read` (plan) and `svc-chatwoot-host` (apply) | `plan/` and `apply/chatwoot-host.env` as `VULTR_API_KEY` | `vultr-service-keys` |
| Tailscale join clients (`auth_keys` for apply, `auth_keys:read` for plan) | `plan/` and `apply/chatwoot-host.env` | `chatwoot-host-join-client` |
| Gateway deploy key (public half) | `TF_VAR_gateway_ssh_public_key` in both files, from the gateway-runner role | none (not secret) |
| Tunnel token | the encrypted state, the user data, root-only `/etc/cloudflared/token` | `chatwoot-tunnel-token` |
| Rails secret key base, PostgreSQL and Redis passwords | root-only `/etc/chatwoot/*.env` on the box only | `chatwoot-host-secrets` |

The Cloudflare tokens (platform-stack-setup `chatwoot-host`):

| File | Contents |
|---|---|
| `plan/chatwoot-host.env` | Cloudflare Tunnel Read, Access: Apps and Policies Read, Access: Organizations, Identity Providers, and Groups Read; on arcforge.au Zone Read and DNS Read; item read on `arcforge-platform-tfstate-chatwoot-host`. |
| `apply/chatwoot-host.env` | Cloudflare Tunnel Write, Access: Apps and Policies Write, Access: Organizations, Identity Providers, and Groups Read; on arcforge.au Zone Read and DNS Write; item write on the state bucket. |

## Apply

By its own Deploy record, at the reviewed main SHA, with Samuel's go. The
existing Arc routes, in this order:

1. A gateway runner release with this stack's admission. The gateway
   runs a pinned release (`platform_runner_release` in
   `ansible/inventory/hosts.yml`), not main's copies of its tools, so a
   pull request adds a release that carries main's `platform-tofu`,
   `platform-reviewed-apply`, `platform-key-window`, `mint-token` and
   operator lines, and selects it. Then the role run at main (it also
   installs the `chatwoot-deploy` key).
2. `1166 order-state-buckets SHA`: `tofu/bootstrap` makes
   `arcforge-platform-tfstate-chatwoot-host`.
3. `1196 stack-state-key-chatwoot-host SHA`: the ciphertext goes into
   `secrets/tofu-state/chatwoot-host.sops.yaml` by pull request; merge,
   role run.
4. `sitting stack-keys-chatwoot-host -`: the two key files.
5. Role run again: the deploy key's public half goes into both files.
6. The Vultr keys: an apply of `tofu/vultr-identities` (Samuel's owner key,
   one YubiKey sitting, its README), then `vultr-place-keys --only
   chatwoot-host-read` and `--only chatwoot-host`.
7. The Tailscale apply of `tofu/tailscale` (the `tag:chatwoot` owner and the
   gateway's SSH grant).
8. The two Tailscale join clients: made in the Tailscale console (one Arc
   browser handoff), placed with `scripts/gateway/place-copied --scopes
   auth_keys apply/chatwoot-host.env TAILSCALE_OAUTH_CLIENT_SECRET` and
   `--scopes auth_keys:read plan/chatwoot-host.env`.
9. `tofu-plan-chatwoot-host SHA`: 8 to add (join key, firewall group, box,
   tunnel, tunnel rule, Access policy, Access app, DNS record), 0 change,
   0 destroy.
10. `1118 tofu-apply-chatwoot-host SHA 8 0` (named go).
11. Check: `https://support.arcforge.au` asks for Arc Forge sign-in; a
    member of the Arc Forge account gets Chatwoot's first admin page; any
    other person is refused. The gateway reaches `chatwoot-1` on SSH.

## Way back

Before any real ticket, take the address off: delete the DNS record and the
tunnel in a pull request, and apply. The box has `prevent_destroy`: to
remove it, a pull request sets that to false with its reason, and the
removal goes through `platform-tofu destroy-target` with a Deploy record.
Vultr keeps the last backups for a short time after removal.

## Tests

```bash
tofu -chdir=tofu/chatwoot-host init -backend=false && tofu -chdir=tofu/chatwoot-host test
```

The CI lane `checks-estate-tofu-test` runs them on each pull request that
touches this stack. The tests plan with fake providers. The first-boot
checks render the template with the stack's own values and two fake
secrets, because the tunnel token is not known in a plan.
