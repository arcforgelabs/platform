# customers

One customer OpenClaw Gateway for each box in `customers/<client id>.yaml`
(platform#117), through [`modules/customer-gateway`](../modules/customer-gateway/README.md).
A version 1 file is one box; a version 2 file lists its boxes
([customers README](../../customers/README.md#many-boxes-per-account-version-2)).
Module instances and the `gateways` output are keyed by box ID, and each
entry names its `account`. A version 1 file keeps its client ID as box ID, so
no address moves. A new customer or box is a file change; this stack does
not change.

The stack also makes the one Access group that every Gateway shares,
`Arc Forge support (customers)`, from every file's `support_email`.

## State and class

Its state holds secrets: each customer's tunnel secret (the token is built from it, so a read-only plan never reads one from Cloudflare, platform#633) and the build service token (customer hosts have no tailnet join key since platform#986). So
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
   DNS for arcforge.space and R2; service tokens since platform#986, added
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
   for selected reviewed main source, a named target and a Deploy record.

## Tests

Offline, with fake providers (no credential, no network):

```bash
cd tofu/customers
tofu init -backend=false -input=false
tofu test
```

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
a box with `build: team-server` (platform#1097): it is one
`module.team_server` with the same names and edge, the standard box beside it
stays a Linode, and the bare metal first boot has no tailnet, no inbound
rule and the tunnel token as a root-only file. The other runs use the real
Vultr provider with the placeholder key and no Vultr resource, so they also
show that a plan with no team server needs no Vultr key.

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
(`public_ips` in the `gateways` output, which every plan and apply prints):

```bash
sudo mint-token mint <client id>-gw-backups \
  --perm 'Workers R2 Storage Bucket Item Write' --bucket <client id>-gw-backups \
  --allow-ip <host IPv4>/32 --allow-ip <host IPv6>/128 \
  --fields s3 --s3-names r2_access_key_id,r2_secret_access_key \
  --env-file /etc/arcforge/secrets/customers/<client id>-backup.env
```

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
