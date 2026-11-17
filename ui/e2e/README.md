# Sign-in test

A real Keycloak 26.8.1 with the `arcforge` theme from this commit signs a new
person in, then lands them on the console demo build. It covers password,
one-time code set-up and sign-in, recovery codes, passkeys on two devices
(through Chromium's virtual authenticator), account steps an app asks for
(Cancel, the email check), the forgotten-password email, and the account
page's Signing in (change the password, add and remove code apps, make
recovery codes), at desktop and phone width.

This is the release tier of the proof standard (Rule 6). In platform CI the
lane `checks-ui-sign-in` runs it when `ui/theme/`, `ui/e2e/`, the ui lockfile,
`tofu/keycloak/` or `ansible/roles/keycloak/` changes. It uses the Keycloak
image pinned in `ansible/roles/keycloak/defaults/main.yml`.

## The realm

`realm-arcforge.json` copies the realm in
`tofu/keycloak/main.tf` (PR #171): login theme, no self sign-up, password
policy, brute-force limits, organisations, required actions (one-time code by
default, passkey, recovery codes) and passkey settings. Differences:

- Mail goes to a Mailpit mail catcher (`mailpit:1025` on the test's Docker
  network; the test reads it on port 8025), not Cloudflare Email Service.
  The email check is off at sign-in; it stays on as an action an app can ask
  for.
- `sslRequired` is `none` and the passkey relying party is `localhost`.
- A public `console` client with a `localhost:4173` redirect stands in for
  Cloudflare Access, which the test cannot run.
- The `arcforge browser` flow and the
  `arcforge reset credentials` flow are made in test set-up through the admin
  API (`useArcforgeBrowserFlow` and `useArcforgeResetFlow` in `keycloak.ts`),
  because a realm import cannot copy a built-in flow.
- Required actions list the stock ones `tofu/keycloak` relies on
  (`UPDATE_PASSWORD`, `delete_credential`, `webauthn-register`), because a
  realm import with a list keeps only what it lists.

- The `console-accounts` client, its fine-grained Users permission and a
  `cloudflare-access` stand-in are made by `accounts.spec.ts` through the
  admin API, as `tofu/keycloak/accounts.tf` makes them. The realm file only
  turns fine-grained admin permissions on (`adminPermissionsEnabled`).
- `useArcforgeBrowserFlow` drops the built-in organization step, as
  `tofu/keycloak` does.
- `useSigninRules` adds the account sign-in rules of
  `tofu/keycloak/signin-rules.tf` (the two roles, their flow steps, the amr
  names) through the admin API, and puts the amr mapper on the `console`
  stand-in client instead of `cloudflare-access`.
- Self sign-up is off, as `tofu/keycloak` has it by default.
  `e2e/sign-up.spec.ts` turns it on through the admin API
  (`useSelfSignUp` in `keycloak.ts`) as `self_registration_enabled = true`
  sets it, with the `profile.tf` rule that only admins edit email and
  username, and puts the realm back after.

- `identity-providers.spec.ts` makes a second realm, `upstream`, as a
  stand-in for Google, Microsoft or GitHub, and the two provider flows of
  `tofu/keycloak/identity-providers.tf` through the admin API.

When `tofu/keycloak` changes, change this file in the same way.

## Run it locally

```sh
pnpm --filter @arcforgelabs/accounts-theme build:jar
docker network create kc
docker run -d --name mailpit --network kc -p 8025:8025 axllent/mailpit:v1.27
docker run -d --name keycloak --network kc -p 8089:8080 -p 9000:9000 \
  -e KC_BOOTSTRAP_ADMIN_USERNAME=admin \
  -e KC_BOOTSTRAP_ADMIN_PASSWORD=local-test-only \
  -v "$PWD/theme/dist_keycloak/arcforge-keycloak-theme.jar:/opt/keycloak/providers/arcforge-keycloak-theme.jar:ro" \
  -v "$PWD/e2e/realm-arcforge.json:/opt/keycloak/data/import/realm-arcforge.json:ro" \
  quay.io/keycloak/keycloak:26.8.1-0 start-dev --import-realm --health-enabled=true
pnpm exec playwright install chromium
pnpm test:sign-in
```

The test builds the console demo into `dist-e2e/` and serves it on port 4173.

## Authenticated claw checkout on the Stripe page (synthetic)

Run pnpm build, then pnpm test:checkout:embedded (the name is from the
embedded form; since 17 November 2026 the console sends the buyer to the full
Stripe page, faked here at checkout.stripe.com). This bounded 390/1280 proof
uses the built UI, real Worker document CSP and Origin guard, native D1 and
explicit synthetic identity/directory/Stripe boundaries. It covers first and
existing-account purchases, lost admission/provider responses, same-order
reload, Create agent routing, revoked Owner access, secret-free status/storage,
and separate payment/setup states. It is not real Access/Keycloak sign-in or
Stripe sandbox acceptance; those remain activation gates. No real card, customer
record or provider request is used. Do not enable checkout from fixture success.
