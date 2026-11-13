# ClawRouter Access stack

The Cloudflare Access locks in front of ClawRouter, the one shared model
router at `clawrouter.arcforge.au`. The router Worker itself stays
hand-deployed by upstream's wrangler route; this stack holds only its locks.
Read-only check of the live rules first: platform#1173.

```text
person  -> Access app "ClawRouter dashboard"
           /dashboard, /v1/session, /v1/playground, /v1/oauth/callback
           Arc Forge sign-in, AND group /arcforge/clawrouter-admins, AND amr = hwk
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

## Not proved yet

- The group path and the `amr` claim come from the access level change in
  `tofu/keycloak` (the Keycloak login work). Their names are variables with
  draft defaults. Change them to the proved names before the first plan.
- Cloudflare Access must receive `amr` as a custom claim of the Arc Forge
  sign-in identity provider (`claims` in `tofu/keycloak/main.tf`), and an
  OIDC claim rule must match one value inside a list claim. Prove both with a
  test person before the Deploy record.
- Hand-built Access apps on the same host may exist (platform#1173). They must
  be imported or removed in the same Deploy record, so that no older app opens
  a path more widely than this stack.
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
