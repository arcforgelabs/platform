# ClawRouter Access stack

The Cloudflare Access locks in front of ClawRouter, the one shared model
router at `clawrouter.arcforge.au`. The router Worker itself stays
hand-deployed by upstream's wrangler route; this stack holds only its locks.
Read-only check of the live rules first: platform#1173.

```text
staff    -> staff Keycloak + security key -> prod-forge-gateway (tailnet)
gateway  -> Access app "ClawRouter Console" (adopted, same ID and audience)
           /dashboard/*, /v1/session*, /v1/playground/*, /v1/admin/*,
           /v1/oauth/callback
           only the staff gateway's service token; then the router's admin token
box      -> no Access app: every other /v1 path; the router checks the box's
           own router key, policy and budget
```

Samuel, 13 November 2026: only the high-level admin sign-in (the staff
Keycloak) and its security gateways may reach router admin and ownership. The
team server is a customer account, with the same tooling as any customer and
no infrastructure access. Every owner role, and every admin role on a serious
server, needs a YubiKey. Model calls use one router key per box. No upstream
request for a smaller admin token now.

No person signs in to these apps from the internet, and the public customer
sign-in ("Arc Forge sign-in") is not used here. Staff reach router admin only
through gateway jobs, after their staff Keycloak sign-in with a security key.

| Resource | What it is |
|---|---|
| `cloudflare_zero_trust_access_service_token.gateway`, `..._policy.gateway` | The one service token that `platform-clawrouter` on prod-forge-gateway sends (#1167). 90 days. |
| `cloudflare_zero_trust_access_application.console` | The hand-built app "ClawRouter Console" (`var.console_app_id`), imported on the first apply. It keeps its five paths, ID and audience; its policies become the gateway token only. |
| `data.cloudflare_zero_trust_access_applications.all` | Read only: every Access app on the host (output `access_apps_on_host`; check `no_hand_built_app_on_host`, by ID). |

## Still open

- The first plan (#1196, 14 Nov 2026) found one hand-built app on the host,
  "ClawRouter Console", on the five upstream paths, with three hand-made
  policies (people, service tokens, Samuel's security key). This stack
  imports it, so its audience tag does not change and the router needs no
  new audience setting. The three old policies stay in the account,
  unattached, until a later delete.
- `adopt_console` is false only in the tests: OpenTofu tests cannot import.
- A staff browser sign-in through the staff Keycloak is possible later, as its
  own decision; it needs Cloudflare to reach that Keycloak's token address.

## Apply

Class `main`, from prod-forge-gateway, with a Deploy record and Samuel's go
line:

1. `platform-tofu new-state-key tofu/clawrouter-access`, then its plan and
   apply tokens (register row `clawrouter-access-stack`).
2. `sudo -n platform-tofu plan tofu/clawrouter-access`; the plan must match
   the Deploy record.
3. `sudo -n platform-tofu apply tofu/clawrouter-access <main commit>`.
4. No hand step for the service token: `platform-clawrouter` reads
   `gateway_access_client_id` and `gateway_access_client_secret` from this
   stack's outputs at each run. The gateway holds only the router's own
   admin token (`clawrouter/admin-token`, placed with `place-key`). A replaced token (`apply -replace`) is used at the next run.
5. Proof on each door: a box key is refused on `/v1/admin`; a browser with no
   token is refused on `/dashboard`; the gateway job reads
   `/v1/admin/policies`; a box model call still works.

## Test

```sh
tofu init -backend=false && tofu validate && tofu test
```
