# Keycloak realm stack

The Arc Forge sign-in (platform#170): Keycloak, self-hosted, by Samuel's
decision of 26 October 2026 (platform#175). The box is
[`tofu/keycloak-host`](../keycloak-host/README.md). This stack configures the
realm through the admin API, over the tailnet only.

```text
person -> https://accounts.arcforge.au/realms/arcforge
          (password plus one-time code, and a passkey if they add one)
       -> Cloudflare Access login method "Arc Forge sign-in" (OIDC, PKCE)
       -> each claw gate (tofu/customers, login: arcforge)
       -> the customer console (tofu/console)
```

One realm, `arcforge`, holds staff and every customer. Each customer is a
Keycloak Organization in it, not a realm of its own: one realm is one OpenID
issuer, and OpenClaw Enterprise takes one issuer per install
(`docs/guides/deploy/oidc-keycloak.md` in openclaw-enterprise, tested in its
CI). The issuer is `https://accounts.arcforge.au/realms/arcforge`.

| Resource | What it is |
|---|---|
| `keycloak_realm.arcforge` | Organizations on. No self-registration, verified email, no duplicate email. Passwords 12 or more, not the username or email, not the last 3. Lockout after 5 failures (wait grows to 15 minutes). Sessions: idle 1 h, at most 10 h. Mail through `smtp-relay.gmail.com:587` (STARTTLS) from `noreply@arcforge.au`, allowed by IP, so no password is stored. Passkeys on the login form. |
| `keycloak_realm_events.realm` | `arcforge` and `master`: sign-in and admin events with details, 90 days, to `jboss-logging` (the journal), for the Wazuh rules (platform#185). |
| `keycloak_required_action.configure_totp` | Default action: every account sets up a one-time code at first sign-in, and the browser flow asks for it each time. |
| `keycloak_required_action.register_passkey` | Enabled, not forced: a person can add a passkey. |
| `keycloak_role.role` | `claw.admin`, `claw.user`, `support`. |
| `keycloak_openid_client_scope.groups` + mapper | A flat `groups` claim (group names, no path) in the ID token, access token and user info. tofu/customers makes one group `claw:<name>` in each customer's organisation (later change). |
| `keycloak_openid_client.cloudflare_access` | Confidential, code flow with PKCE S256, no password grant, no implicit flow, returns only to the Zero Trust callback. Default scopes `basic`, `profile`, `email`, `groups`, `organization`. |
| `cloudflare_zero_trust_access_identity_provider.arcforge` | Access login method `Arc Forge sign-in` (OIDC, PKCE, claims `groups` and `organization`). Claw gates and the console look it up by this name only. |
| `keycloak_openid_client.console` | Only when `console_hostname` is set: for the console's seats step. |

Keycloak cannot push removals to Access (no outbound SCIM), so the console
session is 8 h: a removed person loses access at their next sign-in.

## Recovery

No path skips the second factor. Samuel's rule (26 Oct 2026): paper
recovery codes are allowed for self-hosted systems only, printed for the
offsite place once that place is planned.

- **Arc Forge break-glass (master realm):** one human admin with a password,
  a one-time code and Keycloak recovery codes on paper, kept offsite. Until
  the offsite place is planned, no human admin exists: the realm is changed
  only by `tofu/keycloak` through the service client, and a lost client is
  re-made from the gateway with `kc.sh bootstrap-admin service` on the box.
- **Customer people:** a lost one-time code is reset by their organisation
  admin or by Arc Forge support, after an identity check. No customer gets
  recovery codes yet.

## Credentials

Names only, root 0600 on prod-forge-gateway in
`/etc/arcforge/secrets/platform/`.

| File | Contents |
|---|---|
| `plan/` and `apply/keycloak.env` | `KEYCLOAK_CLIENT_ID=platform-tofu`, `KEYCLOAK_CLIENT_SECRET` (the `admin_client_secret` the role gives Keycloak at first start), `CLOUDFLARE_API_TOKEN` (Access Identity Providers Read; Write for apply), the state bucket's `AWS_*`. |

The first-start admin client is a temporary bootstrap client in the master
realm. Before the first customer, replace it with a permanent service client
that holds only the roles this stack needs, and delete the bootstrap one.

## Apply

After `tofu/keycloak-host` and the Ansible role (its README, Apply), by
Deploy record from the gateway: `platform-tofu new-state-key tofu/keycloak`,
write the env files, `platform-tofu apply tofu/keycloak`. Then sign in once as
a test person through a claw gate and check that Access sees `groups`.

## Tests

```bash
tofu -chdir=tofu/keycloak init -backend=false && tofu -chdir=tofu/keycloak test
```
