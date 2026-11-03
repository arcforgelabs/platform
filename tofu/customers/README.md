# customers

One customer OpenClaw Gateway for each `customers/<client id>.yaml`
(platform#117), through [`modules/customer-gateway`](../modules/customer-gateway/README.md).
A new customer is one new file; this stack does not change.

The stack also makes the one Access group that every Gateway shares,
`Arc Forge support`, from every file's `support_email`.

## State and class

Its state holds secrets: tailnet join keys, tunnel tokens and R2 tokens. So
its code is planned only from `main`. It is a `pull_request_data` stack
(#119; gateway-runner README, Which job may plan which stack): a pull request
that changes only `customers/<client id>.yaml` files gets a plan of main's code
with those files. Each file must first pass the `customers` schema in
`platform-plan-source`. Keep that schema and `customers/README.md` the same.

Main's code here may use customer file values only as plain resource
arguments, never as a path, URL, provider setting or command (the same
README).

Before the runner can plan it:

1. Done: `customers` is in `state_stacks` in `tofu/bootstrap`. Apply
   `tofu/bootstrap` from a root shell on the gateway to make the bucket.
2. Make `secrets/tofu-state/customers.sops.yaml` on the gateway
   (`platform-tofu new-state-key tofu/customers`), and merge it.
3. Write `plan/customers.env` and `apply/customers.env` on the gateway:
   `CLOUDFLARE_API_TOKEN` (Access, Tunnel, DNS for arcforge.space, R2, and
   account token write for apply), `TF_VAR_linode_token`,
   `TF_VAR_tailscale_oauth_client` (auth_keys with `tag:customer`), and
   `TF_VAR_operator_ssh_public_key`. The gateway has no root shell: mint the
   Cloudflare keys with `mint-token` and the Linode child with
   `scripts/linode/with-parent run`, then place the Tailscale client
   (`--scopes auth_keys:read` for plan, `auth_keys` for apply) and the public
   key with `scripts/gateway/place-copied`.
4. Run the gateway-runner role on the gateway, so it has #119's code and
   policy entry.
5. `tofu/customers` is in `PLAN_STACKS`. Add it to `PLAN_STACKS_MAIN` in
   `plan.yml` only after step 3 is complete: a failed main plan stops every
   apply. Nothing applies until it is also in `APPLY_STACKS`.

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
refused. They do not prove that Cloudflare, Linode or Tailscale accept the
values; only a live plan does.

## The reference build

prod-golden's resources were made by hand. Creating the same names again
fails (the DNS records and the Access app domain exist). Rebuild it under a
new name, or import the hand-built resources, then delete the hand-built
ones. Both wait for Samuel.
