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
| `keycloak_realm.arcforge` | Organizations on. No self-registration, verified email, no duplicate email. Passwords 12 or more, not the username or email, not the last 3. Lockout after 5 failures (wait grows to 15 minutes). Sessions: idle 1 h, at most 10 h. Links in emails an admin sends last 15 minutes. Arc Forge sign-in pages and emails (theme `arcforge`, platform#575). Mail through Cloudflare Email Service (`smtp.mx.cloudflare.net:465`, implicit TLS) as `Arc Forge <noreply@accounts.arcforge.au>`, signed in with the Email Sending token (platform#549). Passkeys on the login form. |
| `cloudflare_email_sending_subdomain.signin` | Onboards `accounts.arcforge.au` as the mail sending subdomain. Cloudflare keeps its mail records on child names (DKIM selector, `cf-bounce`, `_dmarc`), so the sign-in host's tunnel CNAME stays. Email Sending is in public beta (since 16 Apr 2026, SMTP since 8 Jun 2026); the fallback is the Google Workspace relay. |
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

No path skips the second factor, and Arc Forge holds no key into a customer's
sign-in (Samuel, 26 Oct 2026). Customers are in charge of their own people's
security. Our recovery is to the box and its config, by the master processes
below.

### Customer people: recovery codes, offered, not forced

Recovery codes are on for the `arcforge` realm (`recovery_codes_enabled`,
default `true`). This is the same pattern as Cloudflare, GitHub and Google:

| Need | What happens |
|---|---|
| Set up | The person opens Account, Signing in, Recovery codes, and saves or prints the sheet. Keycloak shows the codes once only. Each code works once. |
| Use | At sign-in, when the authenticator is lost, the person picks "Recovery code" in place of the one-time code. |
| Rotate | The person makes a new sheet in the same place. The old sheet stops working. Do this after any code is used or a sheet may be seen. |
| Lost everything | The organisation admin (or Arc Forge support, at the organisation admin's request) checks who the person is out of band, then removes the person's one-time code and recovery codes, so the person sets them up again at next sign-in. Nobody reads or resets a code for them. This is the admin reset that Okta and Microsoft Entra use. |
| Turn off | Set `recovery_codes_enabled = false` and apply by Deploy record. Nobody can set up new codes. Remove existing ones per person, as above. |

Arc Forge never sees, keeps or prints a customer's recovery codes. Codes are
stored hashed by Keycloak.

### Arc Forge: the box and its config

- **Today:** the master realm has no human admin. The realm is changed only
  by `tofu/keycloak` through the service client. A lost client is re-made on
  the box from the gateway with `kc.sh bootstrap-admin service`. The box
  itself is rebuilt from code, and the database from the encrypted nightly
  dump (gateway's age key).
- **Later, step 6.2 (platform#215, phase 6):** paper break-glass, the same
  as for staff systems, once an offsite place exists. One change here adds
  `CONFIGURE_RECOVERY_AUTHN_CODES` in the master realm and one human admin
  who sets a password, a one-time code and recovery codes at first sign-in on
  the tailnet admin console, and prints them in that same sitting (they are
  shown once). No reinstall, and no secret passes through OpenTofu state.
  This admin runs the box; it is not a way into a customer's people.

## Credentials

Names only, root 0600 on prod-forge-gateway in
`/etc/arcforge/secrets/platform/`.

| File | Contents |
|---|---|
| `plan/` and `apply/keycloak.env` | `KEYCLOAK_CLIENT_ID=platform-tofu`, `KEYCLOAK_CLIENT_SECRET` (the `admin_client_secret` the role gives Keycloak at first start), `CLOUDFLARE_API_TOKEN` (Access Identity Providers Read, Zone Read and Email Sending Read for arcforge.au; Write for apply), the state bucket's `AWS_*`. `platform-keycloak realm` adds the client secret and `TF_VAR_mail_token` from OpenBao. |
| `TF_VAR_mail_token` | A separate Cloudflare token with Email Sending Write only, minted with `mint-token --ttl 90d --fields cf --openbao-path keycloak-customer/mail` (field `CLOUDFLARE_API_TOKEN`). It is Keycloak's SMTP password (the user name is the literal `api_token`), so it sits in the realm and in this stack's encrypted state. Rotate: the mint writes a new OpenBao path only, so remove `secret/keycloak-customer/mail` first (the old token keeps working in the realm), mint, run the realm step, then revoke the old token. Register row `keycloak-mail-token`. |

The first-start admin client is a temporary bootstrap client in the master
realm. Before the first customer, replace it with a permanent service client
that holds only the roles this stack needs, and delete the bootstrap one.

## Apply

After `tofu/keycloak-host` and the Ansible role (its README, Apply), by
Deploy record from the gateway: `platform-tofu new-state-key tofu/keycloak`,
write the env files, `platform-tofu apply tofu/keycloak`. Then sign in once as
a test person through a claw gate and check that Access sees `groups`, and
send one password-reset mail each to a Gmail and an Outlook inbox. Check that
it lands in the inbox from `Arc Forge <noreply@accounts.arcforge.au>`, and
read its DKIM and DMARC result in the message headers (platform#549).

## Tests

```bash
tofu -chdir=tofu/keycloak init -backend=false && tofu -chdir=tofu/keycloak test
```

The real sign-in test lives in arcforgelabs/console (`e2e/`, console PR
#13). It runs before each console release on Keycloak 26.8.1 with the theme,
and `e2e/realm-arcforge.json` copies this stack: realm settings, required
actions and the `arcforge browser` flow. It covers a password, a one-time
code, a recovery code and a passkey. When you change any of those here,
change that file in the same week, or ask the console owner to.
