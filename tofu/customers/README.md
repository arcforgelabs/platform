# customers

One customer OpenClaw Gateway for each `customers/<name>.yaml`
(platform#117), through [`modules/customer-gateway`](../modules/customer-gateway/README.md).
A new customer is one new file; this stack does not change.

The stack also makes the one Access group that every Gateway shares,
`Arc Forge support`, from every file's `support_email`.

## State and class

Its state holds secrets: tailnet join keys, tunnel tokens and R2 tokens. So
it is a `main` stack (gateway-runner README, Which job may plan which
stack): only a run on `main` gets its passphrase and keys. A pull request
cannot get a live plan of it today. How a customer pull request gets its plan
is the open decision in platform#117.

Before the runner can plan it:

1. Add `customers` to `state_stacks` in `tofu/bootstrap` (its state bucket).
2. Make `secrets/tofu-state/customers.sops.yaml` on the gateway.
3. Write `plan/customers.env` and `apply/customers.env` on the gateway:
   `CLOUDFLARE_API_TOKEN` (Access, Tunnel, DNS for arcforge.space, R2, and
   account token write for apply), `TF_VAR_linode_token`,
   `TF_VAR_tailscale_oauth_client` (auth_keys with `tag:customer`), and
   `TF_VAR_operator_ssh_public_key`.
4. Add `customers: main` to `platform_plan_stacks`, and the stack to
   `PLAN_STACKS_MAIN`. Nothing applies until it is also in `APPLY_STACKS`.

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
is not built yet and a file whose `name` differs from its file name are
refused. They do not prove that Cloudflare, Linode or Tailscale accept the
values; only a live plan does.

## The reference build

prod-golden's resources were made by hand. Creating the same names again
fails (the DNS records and the Access app domain exist). Rebuild it under a
new name, or import the hand-built resources, then delete the hand-built
ones. Both wait for Samuel.
