# ClawRouter Access stack

The Cloudflare Access locks in front of ClawRouter, the one shared model
router at `clawrouter.arcforge.au`. The router Worker itself stays
hand-deployed by upstream's wrangler route; this stack holds only its locks.
Read-only check of the live rules first: platform#1173.

```text
person  -> Access app "ClawRouter dashboard"
           /dashboard, /v1/session, /v1/playground, /v1/oauth/callback
           Arc Forge sign-in, AND group /clawrouter-admins, AND amr contains hwk
gateway -> Access app "ClawRouter admin interface", /v1/admin
           the gateway service token (precedence 1), or the same person rule (2)
           then the router's own admin token
box     -> no Access app: every other /v1 path; the router checks the box's
           own router key, policy and budget
```

Samuel, 13 November 2026: all staff use a second step, and the factor for
each access level is a policy that the organisation owner sets. The router
admin level needs a hardware security key. Model calls use one router key per
box. No upstream request for a smaller admin token now.

| Resource | What it is |
|---|---|
| `cloudflare_zero_trust_access_policy.admins` | Allow: Arc Forge sign-in, and both require rules: the admin group path in `group_paths`, and `hwk` in `amr`. Session 1 hour. |
| `cloudflare_zero_trust_access_service_token.gateway`, `..._policy.gateway` | The one service token that `platform-clawrouter` on prod-forge-gateway sends (#1167). 90 days. |
| `cloudflare_zero_trust_access_application.people` | The four upstream people paths. Only Arc Forge sign-in, no chooser. |
| `cloudflare_zero_trust_access_application.admin` | `/v1/admin`: the gateway token first, then the admins rule, because the dashboard calls the admin interface in the browser. |

## Proved, and still open

- Proved on Keycloak 26.8.1 (#1187): members of `var.clawrouter_admins` in
  `tofu/keycloak` are in `/clawrouter-admins` (claim `group_paths`), and a
  security key sign-in carries `amr` = `["pwd", "hwk"]` in the ID token and
  the Access sign-in.
- The sign-in that first adds a security key carries only `["pwd"]`. The
  dashboard refuses that one sign-in; the next sign-in passes. This is safe.
- Deploy #1191 (the #1187 apply) must be verified before this stack, or the people door admits nobody
  (the gateway door still works).
- Hand-built Access apps are on the same host: Arc's anonymous read
  (platform#1173) shows an Access login on `/dashboard/home` and
  `/v1/admin/policies`. The plan lists every app on the host (output
  `access_apps_on_host`) and warns (check `no_hand_built_app_on_host`) for each
  app this stack does not own. Each one is imported or removed in the same
  Deploy record, so that no older app opens a path more widely than this stack.
- The router checks Access tokens against its configured audience. After the
  apply, the router owner sets the new `people_aud` and `admin_aud` values.

## Apply

Class `main`, from prod-forge-gateway, with a Deploy record and Samuel's go
line:

1. `platform-tofu new-state-key tofu/clawrouter-access`, then its plan and
   apply tokens (register row `clawrouter-access-stack`).
2. `sudo -n platform-tofu plan tofu/clawrouter-access`; the plan must match
   the Deploy record.
3. `sudo -n platform-tofu apply tofu/clawrouter-access`.
4. Write `gateway_access_client_id` and `gateway_access_client_secret` into
   `/etc/arcforge/secrets/platform/clawrouter/admin.json` (root only).
5. Proof on each door: a box key is refused on `/v1/admin`; a sign-in with a
   code app (no security key) is refused on `/dashboard`; the gateway job
   reads `/v1/admin/policies`; a box model call still works.

## Test

```sh
tofu init -backend=false && tofu validate && tofu test
```
