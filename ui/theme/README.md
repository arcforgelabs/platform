# Arc Forge sign-in theme

The Keycloak login theme `arcforge` for `accounts.arcforge.au`. It uses
[Keycloakify](https://www.keycloakify.dev) (MIT), the passkey mark from
[Primer Octicons](https://github.com/primer/octicons) (MIT) and the same Arc Forge
tokens as the console (`../src/styles/theme.css`).

Every page keeps Keycloakify's own page logic, so the realm features work:
organisation identity-first login, passkeys, two-step setup (TOTP), passkey
registration, email check and password reset. `src/login/Template.tsx` gives
the frame, and `src/login/KcPage.tsx` maps Keycloak's class names to
Tailwind classes. Keycloak's default CSS is off.

The card sits at the optical centre (free space 2:3 above and below). On
the sign-in page (`src/login/pages/Login.tsx`) every identity provider of
the realm is a neutral "Continue with ..." button above an "or" line. Email
and password stay the main action and passkey stays under it: a provider is
an extra, never required. With no provider in the realm the page starts at
the email form.

Every step has the same shape, as Google, Microsoft, GitHub and Stripe do
(Samuel, 17 Nov 2026): title, then the account chip once the email is known
(initial, email, and a link to use another account), then one line that
says what to do (`lead` in `src/login/ui.ts`), then the fields and one main
button. A one-time code is six boxes in two halves (`src/login/CodeField.tsx`,
input-otp): one real field behind them keeps paste, phone autofill and
screen readers working. The sign-in code page sends itself on the last
digit. A recovery code stays one plain field, because it is long.

## Run it

```sh
pnpm dev                    # mock data: open /?page=login.ftl
                            # add &sso=google,microsoft,github for provider buttons
                            # add &user=jordan@example.com for the account chip
pnpm build:jar              # dist_keycloak/arcforge-keycloak-theme.jar
```

`build:jar` needs Java and Maven. The JAR is for Keycloak 26 and later.

## Email theme

The same JAR holds the `arcforge` email theme (`src/email/`, plain Keycloak
FreeMarker, parent `base`). Design approved by Samuel on 2 November 2026.

- `email-src/layout.mjml` is the layout. `email-src/build` compiles it with
  MJML 4.15.3 into `src/email/html/template.ftl`. Do not edit that file by
  hand; change the MJML and run the build.
- `html/executeActions.ftl`, `password-reset.ftl`, `email-verification.ftl` and
  `org-invite.ftl` (account invite)
  give a title, one line and one button. Every other Keycloak email keeps its
  base text inside the same layout.
- `messages/messages_en.properties` holds the plain words, the subjects and
  the plain-text versions.
- `text/org-invite.ftl` and `html/org-invite.ftl` show the account name
  without the ` (<account ID>)` tail that keeps Keycloak names unique. The
  invite subject names no account, because Keycloak fills it from the
  stored name.
- The logo is `resources/img/logo.png`, served by Keycloak at
  `${url.resourcesUrl}/img/logo.png` (Gmail does not show SVG).
- No open or click tracking.

To use it, a realm sets `email_theme = "arcforge"` (platform `tofu/keycloak`).

## Deploy

A theme release is the manual workflow **Accounts Theme Release**
(`.github/workflows/accounts-theme-release.yml`, Samuel, 15 Nov 2026). It
builds the JAR from `main` with no secret and attaches
`arcforge-keycloak-theme-<version>.jar` and its `.sha256` to the platform
release `accounts-theme-v<version>`. Run it with `dry_run` first; a real run
is a release and needs Samuel's go. Releases up to v0.3.0 are on the archived
`arcforgelabs/console` repository.

The customer Keycloak role (`ansible/roles/keycloak`) installs the pinned
JAR in `/opt/keycloak/providers`, and `tofu/keycloak` sets the realm's login
and email theme to `arcforge`. This repository is private, so the box cannot
download a platform release. `platform-keycloak playbook` fetches the JAR on
the gateway with a short-lived `contents=read` App token
(`scripts/keycloak/fetch-theme.py`), checks its SHA-256 against the pin and
the role copies it to the box. A new release goes live by a pull request that
sets `keycloak_theme_version` and `keycloak_theme_sha256` (from the release's
`.sha256` file), then the role run on its Deploy record.

The staff realm uses only the email theme, which this change does not alter;
`ansible/roles/staff-keycloak` keeps v0.3.0 until a staff page needs a newer
JAR.
