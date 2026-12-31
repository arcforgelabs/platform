# customers

One customer OpenClaw Gateway for each box in `customers/<client id>.yaml`,
through [`modules/customer-gateway`](../modules/customer-gateway/README.md).
A version 1 file is one box; a version 2 file lists its boxes
([customers README](../../customers/README.md#many-boxes-per-account-version-2)).
Module instances and the `gateways` output are keyed by box ID, and each
entry names its `account`. A version 1 file keeps its client ID as box ID, so
no address moves. A new customer or box is a file change; this stack does
not change.

The stack also makes the one Access group that every Gateway shares,
`Arc Forge support (customers)`, from every file's `support_email`.

## One state for each box

`c0test` is retired. Its file is removed from `customers/`.
Its historical shared-state entry does not declare a box.
See [retirement limits](../../customers/README.md#retired-test-box-c0test) before any shared-state cleanup.

Each box has its own OpenTofu state, so two boxes build at the same time and
an apply can change only the box of its own state. The OpenTofu workspace
names the state:

| Workspace | State object in the bucket | Holds |
|---|---|---|
| `default` (the shared state) | `terraform.tfstate` | The shared support group, the build token, and the boxes that `shared_state_boxes` names (the boxes built before 13 November 2026: `c0test`) |
| `box-<box id>` | `boxes/box-<box id>/terraform.tfstate` | That one box, and nothing else |

The stack plans a box only in the state that holds it (`main.tf`,
`state_boxes`). The own state of a box makes neither shared resource: it
reads the ID of the support group and of the build token from Cloudflare by
their exact names, never the token's secret. So the shared state must be
applied before the first box. A box of `shared_state_boxes` has no own state
(a plan there stops), and no box is added to that list: a box leaves it when
it is built again in its own state.

On the gateway the state of one box is `tofu/customers@box-<box id>`, in
every `platform-tofu` mode but `new-state-key` (the stack has one state
passphrase):

```bash
sudo -n platform-tofu plan tofu/customers@box-b4x9tz
sudo -n platform-tofu list-outputs tofu/customers@box-b4x9tz
```

`platform-tofu` checks the name, sets the workspace after `init` and takes
the host lock `customers@box-<box id>`, so a run on one box does not wait for
a run on another box or on the shared state. No one runs `tofu workspace`:
the first plan with write keys makes the state (the order runner, or an
`apply`), and a plan with the read-only plan keys needs it to exist. The
order runner may use only the own state of a box; the shared state is closed
to it. `platform-customer-gateway` reads the build token from the shared
state and, for a box that the shared state does not list, the box's
`gateways` and `host_secrets` entries from its own state.

The following instructions remove an entire logical box. To retire a superseded server, keep the box in its customer file. Follow the [ownership handoff](../../docs/operations/server-retirement.md) before enabling the new writer. Never manage the same compute from both systems.

To remove a box, remove it from its customer file and apply its own state
(the same delete rules as before). The empty state object stays in the
bucket. An Owner's box delete from the console does this through the order
runner (docs/gateway-access.md, The order runner): the box moves to
`removed` in its file, and the box's backup bucket leaves its state first
(`state rm`), so the delete plan never deletes the bucket or its copies.

A `team-cloud` box on a bigger size has a `plan` line in its customer file
(platform#814), which is the host's Vultr plan. An Owner's resize from the
console changes it through the order runner: one in-place update of the
host's plan, up only (Vultr restarts the box once).

## Reef after the move

For the Reef workspace, the root `reef_move` resources own the active server and
disk. The original Team Cloud module owns shared Access, DNS, backup storage
and the 01 disk definition. The operator manually terminated 01. Its instance
and firewall are disabled by default in code. Verify the disk, firewall and
published outputs independently. The [old procedure](../../docs/gateway-access.md#historical-reef-01-retirement-2779-never-replay)
is historical. Never replay either plan.
Do not remove the customer file, use a box-wide delete, repurpose the old
volume, or apply the shared SSH pilot to reconcile this workspace.

## State and class

Its state holds secrets: each customer's tunnel secret (the token is built from it, so a read-only plan never reads one from Cloudflare) and the build service token (customer hosts have no tailnet join key). So
its code is planned only from `main`. It is a `pull_request_data` stack
(#119; gateway-runner README, Which job may plan which stack): a pull request
that changes only `customers/<client id>.yaml` files gets a plan of main's code
with those files. Each file must first pass the `customers` schema in
`platform-plan-source`. Keep that schema and `customers/README.md` the same.

Main's code here may use customer file values only as plain resource
arguments, never as a path, URL, provider setting or command (the same
README).

Before an operator can plan it:

1. Done: `customers` is in `state_stacks` in `tofu/bootstrap`. Apply
   `tofu/bootstrap` from a root shell on the gateway to make the bucket.
2. Make `secrets/tofu-state/customers.sops.yaml` on the gateway
   (`platform-tofu new-state-key tofu/customers`), and merge it.
3. Write `plan/customers.env` and `apply/customers.env` on the gateway:
   `CLOUDFLARE_API_TOKEN` (Access apps, policies and service tokens, Tunnel,
   DNS for arcforge.space and R2; service tokens, added
   with `mint-token rotate --only`, see docs/secrets/cloudflare-rotation.toml),
   `TF_VAR_linode_token` and `TF_VAR_tailscale_oauth_client` (auth_keys with
   `tag:customer`). The gateway has no root shell: mint the Cloudflare keys
   with `mint-token` (`--zone 12fe42498f29eb06c3eefc6a147e5625`, the
   arcforge.space zone, which the master token cannot read) and the Linode child with `linode-mint-token`
   (one staff-approve approval), then place the Tailscale client with `scripts/gateway/place-copied`
   (`--scopes auth_keys:read` for plan, `auth_keys` for apply). The
   gateway-runner role adds `TF_VAR_gateway_ssh_public_key`, the public half
   of the gateway's `customers-deploy` key, to both files (deploy keys).
4. Plan it on the gateway: `sudo -n platform-tofu plan tofu/customers`.
   A plan never deploys. Each apply is a separate explicit
   [manual gateway cut](../../docs/gateway-access.md#manual-deployment-cuts)
   for selected reviewed main source, a named target and a journal.
   One exception (#1439): a change to the shared state that touches only
   Cloudflare Access rows (applications, groups and policies, and the two
   listed address moves of the support group and the build token) can go
   through Arc's bounded apply, `1118 tofu-apply-customers <SHA> <add>
   <change>`. It is in the YubiKey lane: Samuel's order names it on the journal. It
   plans with the apply keys, and it stops on any other resource type, the
   own state of a box, a delete or a replace, or counts that differ from the
   record (`platform-reviewed-apply`, `ONLY_TYPES`).

## Tests

Offline, with fake providers (no credential, no network):

```bash
cd tofu/customers
tofu init -backend=false -input=false
tofu test
python3 -I tests/run-workspaces.py
```

`tofu test` plans the shared state. The workspace runner prepares the move
fixture in a temporary folder and removes it on exit. It uses the reviewed
workspace from `reef-move.tf` for that test. Other folders in `tests/state`
use their own names as workspaces. These tests cover the own state of a standard box and of a team
server (only that box, no shared resource, the shared IDs by name), and a
workspace name that is not a box state (refused).

They check what a customer file turns into: names, the Access app settings,
policy lengths, the ingress rules, the bucket, the join key, the Linode and
the firewall. They also check that an empty staff list, a login method that
is not built yet and a file whose `id` differs, or that has no `display_name`, or a client name used as the ID, from its file name are
refused. For version 2 they check one Gateway per box with box-ID names, a
version 1 file beside it with its old names, the per-box grant, and that a
box ID used twice, a per-box field at the top of a version 2 file, another
account's client ID as a box ID and a staff list with `login: arcforge` are
refused. `tofu/maintenance-gateway/tests/edge-contract.py` checks the mock
plan: every box of an `arcforge` account has the one `organization` claim
rule. They do not prove that Cloudflare, Linode or Tailscale accept the
values; only a live plan does.

`tests/team-server.tftest.hcl` and `tests/team-server-host.tftest.hcl` check
a box with `build: team-server`: it is one
`module.team_server` with the same names and edge, the standard box beside it
stays a Linode, and the bare metal first boot has no tailnet, no inbound
rule and the tunnel token as a root-only file. The other runs use the real
Vultr provider with the placeholder key and no Vultr resource, so they also
show that a plan with no team server needs no Vultr key.

## Connect a computer (WARP)

The OpenClaw desktop apps have no Cloudflare Access sign-in, so `warp.tf`
lets a computer pass Access with its person's own WARP sign-in (Samuel,
25 November 2026). It is set once for the account, not per box:

- `warp_enrol` (Access app of type `warp`, and its policy): anyone with an
  Arc Forge login may enrol a computer. Enrolment opens no box.
- `cloudflare_zero_trust_device_default_profile.warp`: Include mode. Only
  `*.arcforge.space`, the sign-in host and the Access team domain go through
  WARP. Edited in place.
- `cloudflare_zero_trust_gateway_logging.warp`: no DNS log for enrolled
  computers, personal data redacted.

Each box Access app accepts the WARP sign-in (`allow_warp` in
`modules/customer-gateway`), and its own Allow policies still decide. The
customer follows the steps in the console (Connect a computer). The keys need
Zero Trust Read (plan) and Write (apply): `docs/secrets/cloudflare-rotation.toml`.

### Exception: Samuel's workstation as a node of the team box

For the retired Access hostname repair, use the
[fixed profile cut](../../docs/gateway-operator-route.md#shared-warp-hostname-repair).
It preserves the c0test staging hold and reports its deferred tunnel rename.
It does not change customer source or hide that difference from the full plan.

Samuel, 27 Nov 2026: X Forge (his workstation) connects to RoboForge on the
internal team box as an OpenClaw node, through this WARP route, with
no approval for each command. He is the only user of that box for now, and
one or two high-trust staff would also be acceptable. This is a convenience
exception, not the target:

- The node gives the agent on the team server command access to X Forge, and through
  it to what X Forge can reach (the tailnet, its Bitwarden SSH agent). That
  goes around the `tag:deploy-lane` ACL of the team server
  ([tag exceptions](../../docs/tag-exceptions.md)).
- The pairing leaves one device token on X Forge (the "nothing on
  workstation" rule allows it only as a temporary session).
- End it when a second person who is not high-trust gets access to the team server,
  or when deploys move to their own agent, whichever comes first: remove the
  device in the console, sign X Forge out of the Cloudflare One client.

## Host key

Each host takes one SSH key: the gateway's `customers-deploy` key. Only the
gateway's root holds its private half, so only the gateway runs
`playbooks/openclaw-gateway.yml` on a customer host, and every sign-in to a
customer host starts on the gateway, where it is logged.

## Backup key

The stack makes each Gateway's bucket, `<client id>-gw-backups`, but not its
key. Cloudflare never lets a token minted by another token hold Account API
Tokens Write, and the apply token is minted from the master (the same reason
as tofu/docs-site's upload key). So after the apply, `mint-token` makes the
key on the gateway, for that bucket only and from the host's own addresses
(`public_ips` in the `gateways` output of the state that holds the box, which
every plan and apply prints; `sudo -n platform-tofu list-outputs
tofu/customers@box-<box id>` for a box with its own state):

```bash
sudo mint-token mint <client id>-gw-backups \
  --perm 'Workers R2 Storage Bucket Item Write' --bucket <client id>-gw-backups \
  --allow-ip <host IPv4>/32 --allow-ip <host IPv6>/128 \
  --fields s3 --s3-names r2_access_key_id,r2_secret_access_key \
  --env-file /etc/arcforge/secrets/customers/<client id>-backup.env
```

With the standing backup minter on (#812 Route A,
`platform_backup_minter_enabled`), no person mints this key. The order runner
runs `platform-order-setup backup-key <box id> <commit>` at stage 7, and that
job runs `mint-token backup-key <box id> --allow-ip ...`. It is the same
token, made with the minter (an R2-only Cloudflare member's token in OpenBao
`secret/platform/cloudflare/backup-minter`, read by the gateway with no
approval), not with the master. Before it is turned on, Arc's job
`1166 order-minter-check <commit>` proves at Cloudflare that the minter can
make this key and nothing wider: no other bucket, no account R2 write, no
DNS, no token that makes tokens. The probe tokens are deleted at once.

Then `sudo -n platform-customer-gateway check|apply <client id> <commit on
main>` (gateway-runner role) runs `playbooks/openclaw-gateway.yml` for that
customer, with the tunnel token from `host_secrets` and this key pair. To
rotate: revoke, mint again, run it again.

The key only works from the host's addresses. A rebuilt host can get new
ones (the c0test rebuild at Deploy #996 kept its IPv4 and got a new IPv6). So
after a rebuild, revoke the key and mint it again with the new `public_ips`
before the role runs.

## The reference build

prod-golden's resources were made by hand. Creating the same names again
fails (the DNS records and the Access app domain exist). Rebuild it under a
new name, or import the hand-built resources, then delete the hand-built
ones. Both wait for Samuel.

## Retired c0test bucket

`retired-c0test.tf` retains the empty `c0test-gw-backups` bucket in the shared state.
Its move changes only the saved resource address.
The bucket keeps `prevent_destroy`.
An own-state plan must not create or manage this bucket.
Do not apply until the actual plan proves a move, with no bucket create or delete.
Inspect every remaining delete and preserve all shared resources.
The source change does not apply or reconcile saved state.

## Pilot for group-based support SSH

The Console grant still targets one box and has a UTC expiry. Arc Forge
SecOps owns group membership. Review pilot box enrollments in [the box
list](../../customers/support-ssh.json). Deliver the verified canonical staff
sign-ins privately as a JSON list in TF_VAR_support_ssh_members via the
admitted place-key route for the customers plan input. Plan and apply use
that same private list. Placement and removal require infrastructure
approval. The list drives the dedicated Access group and membership Worker. Remove an address, revoke
the old Access sessions and wait for already issued certificates to expire
before adding a reassigned address. The pilot list accepts boxes using Arc
Forge sign-in. Keep the named Haven exception until the replacement is
proven and Arc no longer needs it. Both inputs start empty.

The shared state installs the membership Worker and a read-only lookup
credential per opted-in box. Before activation, install the reviewed gateway
tools and run the existing `customers-key-scopes` job with the Cloudflare
credential owner. Verify Workers Scripts Read for plan, Workers Scripts Write
for apply, and Workers Routes Write for apply on the arcforge.space zone.
The reviewed plan must name the new Worker, its custom domain,
the dedicated Access group and only the pilot lookup credentials. Use the
attended deployment cut. The bounded Access-only shared command cannot
deploy the Worker.

Apply the shared state first, verify the lookup service, then converge the
host with its grant closed before applying the SSH application policy for
that box. Use the existing gateway customer job to install the host gate.
Each apply validates the full SSH configuration. On the first run and when
managed files change, the role uses OpenSSH's native systemd reload
notification and confirms that the tunnel's local SSH origin answers before
recording a boot-local receipt. The origin probe waits for socket activation
when needed. An unchanged run skips the reload. A failure leaves no receipt
and retries on the next run. Confirm native reload notification on both a
stock and an existing pilot image, then verify actual admission through the
running listener.
For the first Reef shared plan, preview the fixed four additions with
`sudo -n platform-tofu plan tofu/customers --reef-support-only` from the
reviewed checkout. It uses read-only credentials. It keeps the pending
c0test bucket move out of its temporary copy and checks for any extra
changes before printing a receipt. Normal plans still include the move.
The receipt is for review of the preview. Use the approved gateway route
for a separately reviewed, saved Reef plan before changing live resources.
If OpenTofu cannot read the saved file, the exact approved checkout can
report the same run's four actions from OpenTofu's structured progress log.
That receipt says `actions-only` and `apply_ready: false`. Check the saved
plan's resource settings and fresh lookup credential before any apply.

For the initial Reef setup, `sudo -n platform-tofu plan tofu/customers --reef-support-save`
from Samuel's gateway account and the same reviewed checkout checks the four
actions and their public settings in the saved file. It also confirms the
approved roster input and absence of an existing lookup. The gateway keeps the encrypted file in root custody
and prints its SHA-256 with the shared state fingerprint. The receipt shows
`approved: false` and `applied: false`. Use a separate plan-bound approval
before any write.

Before that approval, run `sudo -n platform-tofu plan tofu/customers --reef-support-verify <saved-plan-sha256>`
from the reviewed Customers checkout. The command checks the retained file
and reads the current shared state. It refuses a checkout without the
Customers inputs and reports if the saved state no longer matches.

A pilot rollback should close the host grant and verify denial before
removing the box from the pilot list. A converted host keeps the group gate
closed if its lookup credential goes missing. Removing a box from the pilot
does not restore the old static principal.

### Open a support session from the gateway

Use this for the approved Reef pilot. For routine support, use it on a box
that has passed the rollout and has an open timed grant. Choose the box ID
shown in Console. The SSH hostname is `BOX_ID-ssh.arcforge.space`,
where `BOX_ID` is that exact ID. The host address stays the same if the
customer renames the agent. Wait for the host receipt that says its grant
is active.

Sign in to `prod-forge-gateway` with your own account. Use the gateway's
installed `cloudflared` from your personal shell. Before the first use on a
box, get its public SSH host key from the verified onboarding record or
from the host through its existing trusted admin path. Pin that key for
the exact SSH hostname in your `~/.ssh/support-known-hosts`. If the pin is
missing or the server presents a different key, stop and verify the host
before changing the file.

```bash
box_id="${BOX_ID:?Set BOX_ID to the approved box ID from Console}"
host="$box_id-ssh.arcforge.space"
pins="$HOME/.ssh/support-known-hosts"
key="$HOME/.cloudflared/$host-cf_key"

[[ $box_id =~ ^[bc][0-9a-hjkmnp-tv-z]{5}$ ]] &&
  ssh-keygen -F "$host" -f "$pins" >/dev/null &&
  cloudflared access ssh-gen --hostname "$host" &&
  ssh-keygen -L -f "$key-cert.pub"
```

If the gateway prints an Access sign-in link, open it privately in your
browser and sign in as yourself. Before connecting, check
its full signed key ID, its matching local-part principal, the signing CA
from the approved box record, and the validity time. The certificate and
key names match [Cloudflare's pinned client](https://github.com/cloudflare/cloudflared/blob/2026.8.2/cmd/cloudflared/access/cmd.go#L38-L48).

Connect from the same shell using that certificate. `arcforge` is the
account on the customer host.

```bash
env -u TUNNEL_SERVICE_TOKEN_ID -u TUNNEL_SERVICE_TOKEN_SECRET \
  -u TUNNEL_SERVICE_DESTINATION -u TUNNEL_SERVICE_URL \
  ssh -F /dev/null -o StrictHostKeyChecking=yes -o UpdateHostKeys=no \
  -o "UserKnownHostsFile=$pins" -o GlobalKnownHostsFile=/dev/null \
  -o IdentityAgent=none -o IdentitiesOnly=yes -o PreferredAuthentications=publickey \
  -o 'ProxyCommand=cloudflared access ssh --hostname %h' \
  -i "$key" -o "CertificateFile=$key-cert.pub" "arcforge@$host"
```

If the connection fails, record which step stopped. Check the grant
receipt, certificate, host pin, and fresh SSH admission separately. End
your shell when the support task is done. Follow the connection check
below if a grant is ended while a shell is still open.

OpenSSH checks the box's Access CA, exact signed certificate key ID and
matching local-part principal. A verified full Arc Forge address must match
the live roster on each new authentication. OpenSSH checks expiry locally
even if the membership service is down. An unavailable lookup denies new
support logins. The lookup has a three-second socket timeout and neither it
nor the host uses a positive cache. Gateway build authentication keeps its
service token and deploy key. Customer web policy has its own application. The existing `arcforge` SSH
account has passwordless sudo. Approve staff who are trusted with root
access on the pilot box. The grant gates SSH authentication and does not
constrain actions taken by an admitted shell.
Keep the CLI login chooser and branding checks separate from this rollout.

Membership removal takes effect at the host once the updated Worker serves
the roster at the box. A cached Access session can still issue certificates
until the edge rechecks membership. An already issued certificate still
requires the live check. Measure time from removal through deployment and
propagation in the pilot and agree the maximum operational delay before
rollout. For urgent removal while deployment is pending, use **End support
access now** on open affected grants and confirm the host receipts. Natural
expiry and End now govern new connections. For an established connection
that must end, an admitted host operator matches the full certificate
identity and serial in the SSH acceptance log to the live SSH connection
and terminates only that connection's SSH process tree. Verify the
connection closes and the build lane still works.

Use an approved member and a real nonmember with their own Arc Forge
accounts. On authorized pilot targets, record time, box, grant receipt and
bounded result for:

- A fresh member connection with the expected pinned host key and hostname.
  Verify the issuer supplies the canonical full key ID on both identities
  where certificates are issued. A local-part or alias collision must fail.
- Nonmember absence of admission, then denial after natural expiry and
  after End now. Distinguish edge login, issuance, host pin and certificate
  acceptance.
- Removal during an open grant, using a cached Access session and a still
  valid certificate where possible. Record the last success and first
  refusal. Retry during a lookup outage and confirm expiry still holds.
- Cross-box denial, independent build and web success, and scoped
  termination of one established support connection.

Record each step separately. A saved or queued grant does not confirm that
the host has applied it. Wait for the host job receipt, then check certificate
issuance and fresh SSH admission against the pinned host key. A certificate
minted before a renewal reaches the host can still work after the host has
applied that renewal.

Use the full path to the installed cloudflared.exe or reopen the terminal
if Windows still has a stale PATH after MSI installation. If cached Access
authorization has gone stale, repeat the browser sign-in and approval.
Check the returned certificate's key ID, principal, CA and validity.
Keep tokens, signing URLs, private keys, raw logs and customer data out of
the issue and PR.
