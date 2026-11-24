# Gateway edge

One Cloudflare owner for customer, maintenance and later team Gateways.
Host placement and identity enrollment stay with the caller; this module has
no customer ID, Linode or bare-metal resources.

Inputs explicitly name the UI and widget hostnames, tunnel, backup bucket,
resource display-name prefix, DNS comment, account, zone, Access team and IdP.
The caller supplies the staff addresses/domain and support group. Customer
callers retain their existing domain admission and customer login selection;
internal callers supply individual staff addresses and the reviewed application OIDC IdP.
The maintenance root validates that connection; this transport module deliberately
does not change existing customer admission. See the [staff-facing contract](../../../docs/plans/staff-application-sign-in.md).
This module does not discover or create an identity provider.

The owner creates:

- Staff Access group, staff allow policy (24 h), support allow policy (8 h),
  and one self-hosted UI app with only the supplied IdP, instant redirect,
  hidden launcher and HttpOnly cookies.
- Remotely managed tunnel: UI to localhost:18789 with required Access JWT
  verification for the configured team and application audience; separate
  widget hostname to localhost:18790; catch-all 404.
- Two proxied CNAMEs, dependent on ingress, which depends on the Access app.
  Only the widget renderer shell is outside Access. There is no UI, join,
  worker or API bypass. Host runtime configuration must keep both services
  bound to loopback and set the matching public origins.
- Private Oceania R2 backup bucket with prevent_destroy. No backup API key.
- Optional SSH route (`ssh_hostname`, customer Gateways): its
  own self-hosted Access app whose only policy admits the caller's build
  service token (non-identity, 1 h), a tunnel ingress to `ssh://localhost:2222`
  before the catch-all 404, a third CNAME and an Access short-lived SSH
  certificate CA (public key output).
- Hooks host (`hooks_hostname`, every customer box): a proxied CNAME with no
  Access app, because suppliers cannot pass Access. The name alone has no
  ingress rule, so every request to it ends at the catch-all 404 in the
  tunnel and reaches no service on the box. `hook_routes` adds one exact path
  `^/<supplier>/webhook$` to localhost:18789 for each supplier plugin that is
  on (for example `["hubspot"]`); that plugin checks each request's supplier
  signature before it acts.
- Support access (`support_until`): internal callers pass `"always"`, and
  the support policy is on the UI and SSH apps. Customer callers pass the
  end of the customer's grant (RFC 3339): the support policy is on the SSH
  app only, never the UI, and only while the grant runs (checked against the
  plan time, so Access drops it at the next plan and apply after the end).
  The `support_ssh_expiry` output gives the end as OpenSSH `expiry-time`, so
  the host refuses support certificates after it with no plan or run.

The separate widget origin follows the upstream [dashboard sandbox contract](https://docs.openclaw.ai/web/dashboard-architecture):
the public shell contains no widget documents, credentials or view tickets.
Each Gateway has its own widget name (per gateway, Samuel 13 Nov 2026), never a
shared one. The `openclaw-gateway` role pins `mcp.apps.sandboxPort` to 18790,
the port this tunnel rule uses, and its checks fetch
`https://<widget name>/mcp-app-sandbox` from the gateway on every build.
The [Access topology](https://docs.openclaw.ai/gateway/cloudflare-access)
requires locked-down loopback and identity-provider admission. OpenClaw itself
checks header presence, not the Access JWT signature; cloudflared verifies it.

Outputs are tunnel/app IDs, app audience and bucket name, plus sensitive
host_secrets = { tunnel_token = ... }. State and plans must be encrypted by
the root. The caller owns protected secret delivery and scoped backup-key minting.

## Customer extraction

customer-gateway/edge.tf retains all nine former edge address moves, including
the entire keyed DNS resource and token data source. Customer input/output
contracts, resource names, policies, settings and connector-token semantics
remain unchanged. Keep these moves for existing state. Before any customer
apply, require an authenticated no-change plan: synthetic tests cannot prove
live-state compatibility.

## Offline proof

With OpenTofu 1.13.1, run init -backend=false, validate and test here.
Tests use a fake Cloudflare provider only. Customer acceptance tests remain in
tofu/customers; maintenance assembly/denials and the static state-address
contract are in tofu/maintenance-gateway/tests. No live provider plan or apply
is part of these checks.
