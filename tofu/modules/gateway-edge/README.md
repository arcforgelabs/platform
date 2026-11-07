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

The separate widget origin follows the upstream [dashboard sandbox contract](https://docs.openclaw.ai/web/dashboard-architecture):
the public shell contains no widget documents, credentials or view tickets.
The [Access topology](https://docs.openclaw.ai/gateway/cloudflare-access)
requires locked-down loopback and identity-provider admission. OpenClaw itself
checks header presence, not the Access JWT signature; cloudflared verifies it.

Outputs are tunnel/app IDs, app audience and bucket name, plus sensitive
host_secrets = { tunnel_token = ... }. State and plans must be encrypted by
the root. The caller owns protected secret delivery and scoped backup-key minting.

## New internal tunnel credentials

Only the new maintenance/work roots set `retain_tunnel_secret = true`.
The default remains Cloudflare's token data source for existing customers.
The opt-in retains 32 random bytes in the root's encrypted state, supplies the
base64 secret when creating the remotely managed tunnel, and constructs the
connector token from account, secret and tunnel UUID. Known-tunnel refreshed
plans therefore do not call the write-only token endpoint. Do not widen plan
permissions or disable refresh to work around that endpoint.

This is creation-time selection, **not an existing-tunnel migration or rotation**.
Never toggle it on an existing tunnel or replace the retained random resource.
Recover the encrypted root state before any recovery apply; a new random secret
is not recovery. Record actual creation/rotation dates and Deploy receipts in
the secret register at activation. The sensitive host_secrets handoff is
unchanged; sensitive marking is redaction, not encryption. Plain output hides
it, but raw/JSON state and plan renders contain credentials and need custody.

The wire contract is maintained by [cloudflared 2026.8.2 TunnelToken](https://github.com/cloudflare/cloudflared/blob/2026.8.2/connection/connection.go)
and [ParseToken](https://github.com/cloudflare/cloudflared/blob/2026.8.2/cmd/cloudflared/tunnel/subcommands.go).
Provider [5.27.0 Create/Read](https://github.com/cloudflare/terraform-provider-cloudflare/blob/v5.27.0/internal/services/zero_trust_tunnel_cloudflared/resource.go)
accepts the secret and preserves it during refresh. No provider upgrade or
identity-provider grant change belongs to this repair.

## Customer extraction

customer-gateway/edge.tf retains all nine former edge address moves, including
the entire keyed DNS resource and token data source. The shared edge retains
an additional move from the unindexed token data address to gateway[0].
Customer input/output contracts, resource names, policies, settings and connector-token semantics
remain unchanged. Keep these moves for existing state. Before any customer
apply, require an authenticated no-change plan: synthetic tests cannot prove
live-state compatibility.

## Offline proof

With OpenTofu 1.13.1, run init -backend=false, validate and test here.
The .tftest.hcl cases use a fake Cloudflare provider. The separate regression
uses the real pinned Cloudflare/random providers against synthetic loopback HTTP:

- TOFU=/path/to/tofu python3 -I tests/tunnel-refresh.py
- TOFU=/path/to/tofu python3 -I tests/tunnel-refresh.py --customer

It checks new/known tunnel plans, 32-byte secret retention without a secret in
the refresh response, no token-endpoint request, sensitive plain-plan output,
and the customer's default token semantics and actual token-data state move.
It also invokes the installed cloudflared token command against loopback and
checks its decoded credentials plus a malformed-secret negative; no connector
starts. CLOUDFLARED may select the binary. --baseline omits the new input and
must fail at the write-only token request (also usable on the trusted base).
Initialization downloads providers; the fixture uses disposable local synthetic
state, never backend credentials. This is not Cloudflare service acceptance.

Customer acceptance tests remain in
tofu/customers; maintenance assembly/denials and the static state-address
contract are in tofu/maintenance-gateway/tests. No live provider plan or apply
is part of these checks.
