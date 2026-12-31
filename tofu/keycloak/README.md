# Keycloak realm stack

The Arc Forge sign-in: Keycloak, self-hosted, by Samuel's
decision of 26 October 2026. The box is
[`tofu/keycloak-host`](../keycloak-host/README.md). This stack configures the
realm through the admin API, over the tailnet only.

```text
person -> https://accounts.arcforge.au/realms/arcforge
          (password plus one-time code, and a passkey if they add one)
       -> Cloudflare Access login method "Arc Forge sign-in" (OIDC, PKCE)
       -> each claw gate (tofu/customers, login: arcforge)
       -> the Platform console (tofu/console)
```

One realm, `arcforge`, holds staff and every customer. Each customer is a
Keycloak Organization in it, not a realm of its own: one realm is one OpenID
issuer, and OpenClaw Enterprise takes one issuer per install
(`docs/guides/deploy/oidc-keycloak.md` in openclaw-enterprise, tested in its
CI). The issuer is `https://accounts.arcforge.au/realms/arcforge`.

| Resource | What it is |
|---|---|
| `keycloak_realm.arcforge` | Organizations on. Self sign-up on (`self_registration_enabled`, `registration.tf`, Samuel 16 Nov 2026): when on, a person registers with email and name, sets a password, then checks their email, and the email is the username. Verified email, no duplicate email. Passwords 12 or more, not the username or email, not the last 3. Lockout after 5 failures (wait grows to 15 minutes). Sessions: idle 8 h, at most 10 h (the console signs out after 1 hour with no use itself, `ui/worker/session.ts`). Links in emails an admin sends (account invites too) last 24 hours; staff invites 1 hour; forgot-password links 1 hour; each sign-in step allows 30 minutes before "Action expired". Arc Forge sign-in pages and emails (theme `arcforge`). Mail through Cloudflare Email Service (`smtp.mx.cloudflare.net:465`, implicit TLS) as `Arc Forge <noreply@accounts.arcforge.au>`, signed in with the Email Sending token. Passkeys on the login form. |
| `cloudflare_email_sending_subdomain.signin` | Onboards `accounts.arcforge.au` as the mail sending subdomain. Cloudflare keeps its mail records on child names (DKIM selector, `cf-bounce`, `_dmarc`), so the sign-in host's tunnel CNAME stays. Email Sending is in public beta (since 16 Apr 2026, SMTP since 8 Jun 2026); the fallback is the Google Workspace relay. |
| `keycloak_realm_events.application` | Application sign-in/admin events, 90 days to `jboss-logging`. The existing private `platform-keycloak master-events` operation owns master audit policy; its non-destructive state handoff retains it. |
| `keycloak_required_action.configure_totp` | Enabled, not forced: two-step sign-in is the person's choice (Samuel, 11 Nov 2026). The console suggests it after first sign-in, with Skip. Once set up, the browser flow asks for it each time. |
| `keycloak_required_action.register_passkey` | Enabled, not forced: a person can add a passkey. |
| `keycloak_required_action.update_password`, `.delete_credential` | Enabled, not forced: on Keycloak's account page (Account, Signing in; the console's Sign-in and security page links there) a person changes the password and removes a code app, passkey or recovery sheet. |
| `keycloak_authentication_flow.reset_credentials` | `arcforge reset credentials`, bound as the reset flow: email link, then the person's own second step (one-time code, passkey or recovery code), then the new password. Keycloak's built-in reset flow instead ends with "Reset OTP", which lets the email link alone replace the code app. |
| `keycloak_role.role` | `claw.admin`, `claw.user`, `support`. |
| `keycloak_openid_client_scope.groups` + mapper | Legacy flat `groups` compatibility claim, not safe for new authorization. The companion `group_paths` scope/mapper supplies full namespace-safe paths. |
| `keycloak_openid_client.cloudflare_access` | Confidential, code flow with PKCE S256, no password grant, no implicit flow, returns only to the Zero Trust callback. Default scopes `basic`, `profile`, `email`, `groups`, `group_paths`, `organization`. |
| `cloudflare_zero_trust_access_identity_provider.arcforge` | Access login method `Arc Forge sign-in` (OIDC, PKCE, scope `organization:*`, claims `groups`, `group_paths`, `organization` and `uid`). Claw gates and the console look it up by this name only. |
| `keycloak_openid_client.console` | Only when `console_hostname` is set: for the console's seats step. |
| `keycloak_openid_client.me_account` | `console-account`, the public PKCE client of the console's own account page. Made when `account_page_hostname` is set (default `platform.arcforge.au`), without the confidential console client. |
| `keycloak_openid_client.console_accounts` (`accounts.tf`) | The console Worker's machine key for customer accounts. Service account only. Realm role `manage-organizations`, a fine-grained (version 2) Users permission with `view`, `manage-group-membership` and `map-roles`, and a Roles permission with `map-role` on the two sign-in rule roles only. See Customer accounts. |
| `keycloak_openid_user_property_protocol_mapper.access_uid` | `uid` claim (the Keycloak user ID) on the Access client. |

## Customer accounts

An account is a Keycloak Organization: alias = client ID = account ID
(`customers/README.md`). Owners and Admins are the Organization's own groups
`/owners` and `/admins`. A box's user list is `/boxes/<box id>/operate` and
`/boxes/<box id>/administer`. A box's no-access list is
`/boxes/<box id>/blocked`: the console hides the box from each person on it
and refuses them on every box route, and the box users job leaves them out of
`allowUsers`. Nobody can put an Owner on it, and an Admin can block Users
only. The console Worker reads these live through
`console-accounts` and never trusts a role in a token. Find an account with
`GET /admin/realms/arcforge/organizations?q=alias:<account id>`, then check
the alias.

What the `console-accounts` key can and cannot do (proved on Keycloak
26.8.1 in `ui/e2e/accounts.spec.ts`):

| Can | Cannot (403) |
|---|---|
| Make an account, its groups and invites (`manage-organizations`) | Change a person: email, password, second step, required-action mail |
| List an account's members, a group's members, a member's groups (Users `view`) | Put a person in a realm group (staff or any other) |
| Put a member in or out of an account group (Users `manage-group-membership`); a non-member is refused (400) | Read or change a client |
| Give or take `signin-second-step` and `signin-security-key` (Users `map-roles` and Roles `map-role` on those two roles) | Give any other realm role or a `realm-management` role; make a role |
| | Add or remove a member directly: Keycloak asks for Users `manage` there |

The organization claim: Access asks for `organization:*`, so the claim is a
flat list of every account the person is in. With the plain `organization`
scope, a person in two accounts gets no claim at all, and asking for it
shows a choose-an-organization page. Keep the claim flat: never add ID,
attribute or group mappers to the `organization` scope.

The `arcforge browser` flow has no organization step. Keycloak's built-in
step serves sign-in by an account's own identity provider, found by email
domain. We link none, and with the step the sign-in turns into two pages as
soon as one account exists.

The client secret goes from encrypted state (sensitive output
`console_accounts_client`) to OpenBao
`secret/keycloak-customer/console-accounts-client` (fields `client_id`,
`client_secret`) through `platform-keycloak console-handoff <main SHA>` (Arc:
`1212 keycloak-console-handoff SHA`, named go, check-and-set 0), and from
there to the console Worker as a Worker secret.
Register row `keycloak-console-accounts-client`.

Keycloak cannot push removals to Access (no outbound SCIM), so the console
session is 8 h: a removed person loses access at their next sign-in.

### Self sign-up

`self_registration_enabled` (`registration.tf`, default `true` since 16 Nov 2026, Samuel) turns on
the realm's own registration: "New to Arc Forge? Buy a box" on the sign-in
page, email as the username, then choose a password, then verify the email.
This makes a sign-in only. An account is made on purchase of its first box,
never on its own (Samuel, 11 Nov 2026): the console's Stripe webhook makes it
when the first invoice is paid. The arcforge theme has the Register page. The edge rule `accounts_challenge_sign_up`
(`tofu/edge-rules`) puts a managed challenge on the two registration paths.

Turn it on in this order, each a journal that names the reviewed main
commit:

1. `tofu/edge-rules` apply: the challenge is live before the page exists.
2. A theme JAR release with the Register page, and the Keycloak host role
   run that installs it (`keycloak_theme_version`, role `keycloak`).
3. `tofu/console` apply: the console with "Buy a box". Buying needs the
   checkout bindings (D1 `CHECKOUT_DB` with `ui/worker/migrations`, Stripe
   test keys), which this stack does not bind yet; until then
   the page says "Buying is not connected yet."
4. A pull request that sets the default to `true`, then
   `sudo -n platform-keycloak realm main`. Check: "Buy a box" shows on the
   sign-in page, a test person gets the mail, signs in, and sees "Buy a box"
   in the console.

Undo: a pull request back to `false`, then the same realm apply. People who
already signed up keep their sign-in.

### Sign-in with Google, Microsoft or GitHub (identity-providers.tf)

Each provider is an optional "Continue with ..." button above the email form
(Samuel, 15 Nov 2026). It is never required: email, password and passkey stay
first. Keycloak brokers the provider, so Cloudflare Access and every claw see
only this realm's OpenID Connect issuer, whatever button the person used. No
claw needs a GitHub account.

- A provider is made only when its client ID is set
  (`TF_VAR_<google|microsoft|github>_client_id` and `_client_secret` in both
  `plan/` and `apply/keycloak.env`, by `place-copied`; register rows
  `keycloak-idp-*`). With no client ID there is no button.
- First sign-in, while self sign-up is off: the provider joins an account that
  exists only after the person proves it is theirs (the email link to the
  account address, or the account password). No account is ever made from a
  button; a person with no account sees "There is no Arc Forge account for
  ...". With self sign-up on, Keycloak's own "first broker login" flow makes
  the account.
- Every sign-in: "arcforge after provider" runs the person's own second step
  and the account's sign-in rules (signin-rules.tf) after the provider, with
  the same amr names. A provider sign-in does not skip them.
- Only Google's email is taken as checked. Microsoft (any tenant admin can set
  an unchecked address) and GitHub addresses are checked by Keycloak.

The redirect address for each vendor app is
`https://accounts.arcforge.au/realms/arcforge/broker/<google|microsoft|github>/endpoint`.
Proof: `ui/e2e/identity-providers.spec.ts` on Keycloak 26.8.1, with a second
realm as the provider.

## Recovery

Two-step sign-in is the person's choice. Once set up, no path skips it (the
password reset asks for it too), and Arc Forge holds no key into a customer's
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
| Forgot password | "Forgot password?" sends a link. The link then asks for the one-time code, passkey or a recovery code before the new password, so the email alone never opens the account. |
| Rotate | The person makes a new sheet in the same place. The old sheet stops working. Do this after any code is used or a sheet may be seen. |
| Lost everything | Keycloak does not check identity documents; that would need an extra identity-check provider and is not planned. The organisation admin (or Arc Forge support, at the organisation admin's request) checks who the person is out of band, then removes the person's one-time code and recovery codes, so the person sets them up again at next sign-in. Nobody reads or resets a code for them. This is the admin reset that Okta and Microsoft Entra use. |
| Turn off | Set `recovery_codes_enabled = false` and apply by journal. Nobody can set up new codes. Remove existing ones per person, as above. |

Arc Forge never sees, keeps or prints a customer's recovery codes. Codes are
stored hashed by Keycloak.

### Arc Forge: the box and its config

- **Management source:** ordinary realm changes use the durable
  `platform-management` service account in `arcforge`, not a master admin.
  This source does not establish that migration or retirement is live.
- **Private recovery remains separate:** the existing private host route can
  recreate a temporary master service client with Keycloak's stock
  `kc.sh bootstrap-admin service` procedure (requires stopping Keycloak and
  the correct database configuration; follow the host recovery procedure).
  A saved bootstrap secret is not itself a working recovery route after the
  client is disabled. Verify the host/database recovery path before retirement.
  Do not delete the private host credential, encrypted backups or recovery kit.
  Restore the database from the encrypted nightly dump when rebuilding.
- Master audit policy belongs to the existing `platform-keycloak master-events`
  bootstrap/recovery operation. It preserves unrelated listeners and validates
  the journal listener, admin details and 90-day retention. The policy persists
  after the temporary client is disabled; future master-policy changes use the
  private recovery procedure, never wider application-client roles.
- Master browser sign-in uses the realm's Frontend URL. Keycloak's
  `KC_HOSTNAME_ADMIN` points the console and admin API at the private host,
  and the console still takes its OIDC URLs from the realm's frontend.
  With a working private bootstrap credential, apply
  `sudo -n platform-keycloak master-frontend <main SHA>` from the gateway
  with a Deploy record. This sets only the master's `frontendUrl` to
  `https://prod-keycloak.tail652898.ts.net` and checks master discovery.
  If the bootstrap credential was retired, use private host recovery.
  Verify the private console reaches the sign-in page, the public host
  blocks master, and the public arcforge issuer and sign-in still work.
- **Named emergency admin (step 6.2):** Use the admitted hardware operator
  on the gateway with a Deploy record and the exact installed main SHA.
  Run `sudo -n platform-keycloak master-admin-enroll <main SHA>` in the
  operator's terminal. Enter the approved Arc Forge email and a unique setup password.
  The tool prepares the named account in the private master realm with
  no admin role. It enables passkeys in the existing Keycloak browser flow.
  An existing account without the unprivileged enrollment group needs review.
  Sign in at the private `/realms/master/account/` page and register a
  YubiKey. Keep a separately stored spare key for emergency recovery.
  Once enrollment is verified, run
  `sudo -n platform-keycloak master-admin-activate <same SHA>`. This checks
  for a passkey, removes the setup password, ends any setup sessions and
  grants the master `admin` role. Enter the same approved email when asked.
  Test the private admin console from a
  fresh session with a YubiKey. Check public master denial and the public
  customer issuer. After enrollment, each browser login works directly over
  Tailscale. It requires neither the gateway nor Google or OpenBao sign-in.
  Preserve the private host recovery path as a separate way in.

## Credentials

Names only; existing provider/backend files remain root 0600 on
prod-forge-gateway under `/etc/arcforge/secrets/platform/`.

- `plan/keycloak.env` and `apply/keycloak.env` retain the Cloudflare and
  state-bucket credentials. After validation, `migrate-management` merges only
  the management fields into these existing delivery files (root regular 0600),
  preserving unrelated keys and removing legacy master `KEYCLOAK_*` entries.
  OpenBao remains authoritative; do not hand-edit or invent another secret owner.
- `secret/keycloak-customer/admin-client`: existing temporary
  `platform-tofu` master credential, used only by explicit migration,
  master-audit bootstrap/recovery and retirement steps. Never a normal-apply
  fallback. Retirement disables the client; it deletes neither the client nor
  this recovery custody automatically.
- `secret/keycloak-customer/management-client`: durable secret generated by
  the managed Keycloak client, handed directly from encrypted state to OpenBao
  by the existing root deployment owner with create-only CAS. A retry preserves
  existing custody and validates it; a mismatch stops rather than overwrites.
  The service account has only `manage-realm`, `manage-clients`,
  `manage-users` and `manage-events` on `arcforge/realm-management`, not `realm-admin`,
  impersonation, realm creation or any master role. Browser/password grants are
  disabled. This is realm configuration authority, not a tenant support login.
- `TF_VAR_mail_token`: separate Cloudflare Email Sending Write token from
  OpenBao `keycloak-customer/mail` (field `CLOUDFLARE_API_TOKEN`), minted
  by `mint-token --ttl 90d --fields cf --openbao-path keycloak-customer/mail`.
  Keycloak uses SMTP user `api_token`. The password remains in the realm and
  encrypted state. `platform-keycloak realm` reads it from OpenBao. Arc's plan
  and apply routes (`platform-reviewed-plan`, `platform-reviewed-apply`) read
  only `plan/keycloak.env` and `apply/keycloak.env`, so
  `platform-keycloak mail-delivery <main SHA>` (Arc: `1191
  keycloak-mail-delivery SHA`) copies it there, together with the durable
  management client (the same fields `migrate-management` merges). OpenBao
  stays the source. The token works only from the Keycloak
  box's addresses, so the copy cannot send mail from the gateway.
  The durable client is first made by a reviewed apply (#1191): until it
  is in OpenBao, `bootstrap-delivery` (Arc: `1191 keycloak-bootstrap-delivery
  SHA`, named go) puts the master bootstrap client in `apply/keycloak.env`
  only, and the mail token in both files. Then the count, the reviewed apply
  with Samuel's order, and `management-handoff` (Arc: `1191
  keycloak-management-handoff SHA`, named go): it stores the new client in
  OpenBao with check-and-set 0, checks that it reads arcforge and gets 403
  for master, and puts it in both files in place of the bootstrap client.
  This is `migrate-management` with every live change behind exact counts.
  Keycloak refuses to let a client grant itself an admin role it does not
  hold. To add a role to `management_roles` (for example
  `manage-identity-providers` for the Google and GitHub providers, #1357),
  `bootstrap-regrant` (Arc: `1191 keycloak-bootstrap-regrant SHA`, named go)
  puts the bootstrap client in `apply/keycloak.env` only, then the count, the
  reviewed apply and `management-handoff` as above. The handoff keeps the
  stored durable client (same value) and puts it back in both files.

### Amazon SES (mail-ses.tf, off by default)

Samuel chose Amazon SES in Sydney on 16 November 2026, because Linode closes
SMTP ports 25, 465 and 587 and Cloudflare takes SMTP on 465 only. SES also
listens on 2587, which host blocks do not cover. `scripts/aws/ses-mail`
builds the AWS side (README there); this stack has no AWS provider, so no
run here needs an AWS sign-in.

- The DKIM CNAMEs and the `bounce.accounts.arcforge.au` MX and SPF records
  are in `tofu/keycloak-host` (`mail-dns.tf`, `ses_dkim_tokens`), whose key
  already has DNS Write on the zone.
- `mail_relay` is `ses` by default: Keycloak moves to
  `email-smtp.ap-southeast-2.amazonaws.com:2587` (STARTTLS) at the first
  apply after `ses-mail smtp-key` placed `TF_VAR_ses_smtp_username` and
  `TF_VAR_ses_smtp_password` in `plan/` and `apply/keycloak.env`. Until then
  mail stays on Cloudflare. Place the key only after `ses-mail check` says
  the records read back: `_dmarc.accounts` is `p=reject`. `mail_relay =
  "cloudflare"` moves mail back. In the SES test area (sandbox) SES mails
  only verified addresses (`ses-mail verify-recipient`).
- Key rotation every 90 days: `ses-mail smtp-key`, apply, `ses-mail
  revoke-older`.
  Rotate through the reviewed mint/realm procedure, run `mail-delivery`
  again, then revoke the old token. The plan route also needs the planned
  read-only Cloudflare token (`keycloak-provider-plan`, below); until it is
  minted, only the apply route can plan this stack.
  Register row: `keycloak-mail-token`.

### Restoring missing provider/backend deliveries

This is an existing deployed stack, not a new backend. The parent credential
owner first inventories custody through existing fixed owners; do not read raw
files through SSH, borrow another stack's keys, regenerate the state passphrase,
replace the backend or mint a duplicate when usable custody exists. Keep the
existing `arcforge-platform-tfstate-keycloak` bucket and installed encrypted
`keycloak` state key. Missing/inaccessible state custody is a recovery blocker,
not permission to run `new-state-key`.

When credentials truly are absent and minting is approved, use the installed
`scripts/cloudflare/mint-token` owner (its `--preflight` before a protected parent
read) to create only missing root-0600 `plan/keycloak.env` and
`apply/keycloak.env`: separate bucket-only S3 read versus object-write credentials
with `--fields s3`. Never overwrite an existing file. Add the independently
scoped Cloudflare provider token through the same mint owner with `--append`,
`--fields cf` and reviewed zone/account permissions. The complete Cloudflare
refresh surface in `main.tf` is `cloudflare_zone.site` (selected zone lookup),
`cloudflare_email_sending_subdomain.signin` (selected-zone mail subdomain) AND
`cloudflare_zero_trust_access_identity_provider.arcforge` (selected-account
Access identity provider). Cloudflare is pinned to **5.27.0**; Keycloak **5.10.0**
is a different provider and cannot establish Cloudflare token permissions.
Plan needs all three reads, not mail/zone alone. Do not infer vendor permission
group names from Terraform resource names or reuse apply Write grants: resolve
exact accepted read groups/scopes from the vendor catalog/API contract before
minting. A local mint `--preflight` validates target/format only, not permission
names or remote reachability. If a read-only grant is unavailable, stop for a
scoped decision rather than silently widening the plan token. Planned register
rows `keycloak-state-plan` and `keycloak-provider-plan` remain non-live until
the parent records actual mint/expiry/placement and successful read evidence. Scope/lifetime/register
metadata and actual granted vendor permission names require the credential
owner's review; no broad parent token belongs in either file. SMTP remains the
separate existing OpenBao `keycloak-customer/mail` owner, not a second env copy.

Before migration, new deliveries must not introduce stale
`TF_VAR_management_*` overrides: interactive `platform-tofu apply/tofu` loads
file entries after the fixed owner exports its selected bootstrap/durable
principal. `migrate-management` is the existing owner that later writes the
durable management fields to both files. A conflicting pre-existing principal
requires custody reconciliation, not blind file replacement or an apply.

Then: fresh fixed capture -> strict `profile-review` plus private intent review
-> explicit `profile-adopt` with that exact digest -> reviewed full migration
plan/apply through the installed `platform-keycloak migrate-management` owner
-> durable application access/master denial/full refreshed plan and delivery
checks -> sign-in/revocation/recovery acceptance. Master-audit handoff and
private recovery must pass before separately authorized bootstrap retirement.
Do not run a naked realm apply or infer live acceptance from source tests.

### Explicit migration and retirement gates

These are source routes, **not a report of live retirement**. Use a Deploy
record and reviewed merged main; install the updated existing wrapper with
`platform-role-self` first. No new daemon, admin service or public admin route.

1. Transfer the historical master-events Terraform instance without destroying
   its live policy. The application stack must no longer refresh/manage master
   events. Review the non-destructive state handoff in the plan; do not merely
   remove the resource and accept a destroy. Preserve the existing master
   audit configuration and private recovery. Run
   `sudo -n platform-keycloak master-events main` while bootstrap works.
2. Run `sudo -n platform-keycloak migrate-management main`. It uses the
   bootstrap credential only for the reviewed apply, creates the durable client
   and grants, places its secret in OpenBao, and validates a fresh durable
   token, successful application-realm access, HTTP 403 for master, and a full
   provider refresh/plan. It then updates the existing plan/apply credential
   deliveries and validates again. Any failure leaves bootstrap retirement
   unperformed. A partial file-placement failure is recoverable by rerunning
   migration before retirement; it is never grounds to delete OpenBao custody.
3. `sudo -n platform-keycloak check-management main` repeats read-only
   credential/plan validation. Prove actual write permissions via a separately
   reviewed realm apply and stock Keycloak integration before retirement.
   Ordinary `platform-keycloak realm main` uses only durable custody.
4. After the reviewed Deploy confirms private host recovery and master audit
   handoff, run `sudo -n platform-keycloak retire-bootstrap main`. Its exact
   operator confirmation is `retire platform-tofu`. It revalidates durable
   credentials first, disables only the temporary master client, requires a
   fresh bootstrap token request to return HTTP 401 `invalid_client`, and
   rechecks the durable route. A transport failure is not retirement proof.
   Previously issued bootstrap tokens may survive until their expiry; record
   that expiry/denial evidence before claiming no remaining bootstrap access.

If a response is uncertain, inspect the actual client/token state through the
private recovery owner before retrying. Do not re-enable bootstrap, widen
management roles, remove recovery credentials or delete a client automatically.

## Apply

This is an existing deployed stack: do not regenerate its state key or replace
provider files. Follow the migration gates above first, then run ordinary
reviewed changes by journal through
`sudo -n platform-keycloak realm main` on prod-forge-gateway. The first-ever
bootstrap uses the host owner and explicit migrate-management route, not a
normal-apply fallback. Then sign in once as a test person through a claw gate
and check the selected issuer and namespace-safe `group_paths` claim, and
send one password-reset mail each to a Gmail and an Outlook inbox. Check that
it lands in the inbox from `Arc Forge <noreply@accounts.arcforge.au>`, and
read its DKIM and DMARC result in the message headers.

Use `sudo -n platform-tofu apply tofu/keycloak <main commit> --sure-only` for
Sure's initial client and scopes. Review the saved plan at the gateway prompt.
The command admits creations for those three resources and leaves pending
realm work, including Golden Test retirement, for its own apply.

## Tests

```bash
tofu -chdir=tofu/keycloak init -backend=false && tofu -chdir=tofu/keycloak test
```

The real sign-in test lives in [`ui/e2e/`](../../ui/e2e/README.md). The CI
lane `checks-ui-sign-in` runs it on the Keycloak image of
`ansible/roles/keycloak` with the theme, and `ui/e2e/realm-arcforge.json`
copies this stack: realm settings, required
actions and the `arcforge browser` flow. It covers a password, a one-time
code, a recovery code and a passkey. When you change any of those here,
change that file in the same pull request; the lane runs on both.

## Account sign-in rules (signin-rules.tf)

The second step stays each person's choice unless a rule covers them
(Samuel, 13 Nov 2026). A rule is a realm role that the `arcforge browser`
flow enforces:

| Role | At every sign-in |
| --- | --- |
| `signin-second-step` | A second step (code app, security key or recovery code). A person with none sets up a code app first. A passkey sign-in counts. |
| `signin-security-key` | A security key, also after a passkey. A code app is not enough. |

This stack gives no rule to anyone. An account's Owner picks the rule for
their account on the console's Team page: each person chooses, a second
step for everyone, or a security key for everyone. The console keeps the
choice as the Organization attribute `signin_rule` and gives each member the
role of the strictest rule among all their accounts (`ui/worker/keycloak.ts`;
a role on an Organization group does not count at sign-in). A person who
joins by an invite gets the role at their first console visit. The Arc
Forge account is an account like any other: no group in this public realm
opens infrastructure. Infrastructure admin, ClawRouter included, belongs to
the staff Keycloak and its gateways (Samuel, 13 Nov 2026).

Each step names its method in the token's `amr` claim: `pwd`, `otp` or
`hwk` (security key). The `cloudflare-access` client has the amr mapper and
the Access sign-in passes `amr` through, so a door can ask for `hwk`. The
sign-in that first adds a security key names only `pwd`; the next one names
`hwk`. Proof: `ui/e2e/signin-rules.spec.ts` on the real Keycloak.

## The Arc Forge account (internal.tf)

Arc Forge runs its own boxes in the Platform console as an ordinary account:
the Keycloak Organization identified by `internal_account_id`, the same kind a purchase makes. It is made
here, so it has no price. Its members are the enabled `application_staff`
roster, authoritatively: a console invite or a hand change is put back at the
next apply, and `enabled = false` takes a person out. Its Owner is
`internal_account_owner` (a roster email, a protected operator input like the
roster); the console Worker makes that person Owner at their first call
(`created_by`). Unset owner: no account. The console reads
`internal_account_id` as `STAFF_ACCOUNT_ID`: a member of this account is staff.
Its boxes are Arc Forge's own boxes (tofu/console `internal_boxes`); each box's
stack takes its user list from this account's box groups when its
`account_access` is on (tofu/work-gateway and tofu/maintenance-gateway READMEs).

Samuel retired the Golden Test account, alias `c0test`, on 5 December 2026.
Its Organization and membership definitions are removed.
The staff users, Arc Forge account and owner input remain unchanged.
Before the live delete, inspect member types and their other accounts.
Keycloak can delete managed members when their Organization is deleted.
Do not delete the Organization until required identities are safe.
Use [the two-step removal](../../customers/README.md#golden-test-account-removal): members first, then the empty Organization.
Preserve user identities, their sign-in rules, audit records and shared credentials.
Source removal does not prove live deletion.
The hardware-key operator must review the exact plan before apply.

## Public staff lifecycle and identity ownership (#727/#848)

The public realm is ordinary application identity, including staff. It grants no
private infrastructure identity. Keep existing private staff/master subjects and
Workspace recovery independent; identity@ is not an application staff account.

The code owner is application_staff in staff.tf, applied by the existing
platform-keycloak realm route after the management migration below. The default
roster is empty, not an assertion that production staff exist. Supply reviewed
roster entries through this stack's protected operator inputs; each individual
email is an immutable key with first_name, last_name and enabled. Do not add a
second staff creator to the console. Customer seats/invitations remain separate,
not implemented by this route. The provider recommends federation in general;
this small staff-only roster deliberately reuses the existing stack instead of
introducing a new IdP or customer provisioning product.

Enrollment: apply the reviewed roster through the existing realm operation,
then use these fixed operations on prod-forge-gateway from the reviewed main SHA:

```sh
sudo -n platform-keycloak staff-status <main-sha>
printf '%s\n' '<managed-staff-email>' | sudo -n platform-keycloak staff-invite <main-sha>
```

Both operations use the existing noninteractive `platform-tofu output tofu/keycloak`
mode (which initializes the stack), filtering `.application_staff_subjects.value`
in the pipe; unrelated sensitive outputs are neither stored nor printed. The raw
`platform-tofu tofu` terminal guard stays unchanged. `staff-status` GETs only
those exact managed subjects in public realm `arcforge`. It reports managed/actual
enabled flags, email verification and outstanding required actions, after
matching each actual subject, username and email. An empty roster reports `[]`;
it does not discover/adopt users. `staff-invite` takes one exact managed email on
stdin (never a caller-selected subject, realm, URL or extra command argument).
Both use only durable `platform-management` custody from the existing OpenBao
owner and private origin transport; neither falls back to bootstrap/private staff.
Missing custody, malformed state or mismatched identity stops the operation.
Protected operator input delivery (#876) remains the roster owner; these
operations do not create users or modify that input. The older `scripts/staff-keycloak/kc_admin.py`
serves separate private staff/master passkeys and is not a public enrollment route.

The invitation sends only outstanding stock `VERIFY_EMAIL`, `CONFIGURE_TOTP`
and `UPDATE_PASSWORD` actions (including ownership verification if unverified),
through Keycloak's stock `PUT execute-actions-email?lifespan=3600` (one hour). Disabled roster
entries, disabled actual users and completed enrollment are skipped; unexpected
actions require review. No operator knows/sets a password, marks email verified,
enables registration, or grants application access. No completed password/MFA
is reset. HTTP 204 proves acceptance only, not mail delivery or enrollment.
A failed/uncertain mutation stops without retry: inspect Keycloak/mail events
and the recipient before deciding whether another explicit invocation is safe.
`staff-status` is safe to repeat but does not itself prove whether mail was sent.

After delivered ownership mail and self-service password/second-factor setup,
repeat status and prove that fresh sign-in resolves the expected public subject
before adding per-app grants. Existing accounts that conflict need operator
state/adoption reconciliation, not import=true or a recreated identity. No such
adoption is run here. Live mail, completed enrollment and fresh sign-in remain
activation checks; offline fixture proof cannot establish them.

Revocation: retain the roster entry with enabled=false and apply, keeping its
UUID; deletion/rename is blocked by prevent_destroy. Separately remove Access
and origin grants and perform their session revocation/WS closure before calling
revocation complete. Disabling a Keycloak login alone does not revoke existing
Access tokens or live Gateway connections. This PR does not enable guests; no
absolute-expiry mechanism or active guest-session revocation is claimed.

### Adopt the complete existing user profile before any realm apply

profile.tf changes only email/username edit permissions to admin-only and
drops the required rules of first and last name (sign-up asks for the email
only, Samuel, 17 Nov 2026; people add a name later on the console account
page). It does not supply a replacement stock profile or change
unmanaged-attribute policy. All other adopted validators, required rules,
display names, selectors, permissions, managed attributes, groups and
supported annotations are retained.

Pinned provider 5.10.0 **PUTs the entire profile** on create/update, rather than
merging with a fresh GET. Its read flattens the whole profile; it has no importer.
Its delete resets the profile to near-empty; prevent_destroy blocks that path.
See the pinned [provider owner](https://github.com/keycloak/terraform-provider-keycloak/blob/v5.10.0/provider/resource_keycloak_realm_user_profile.go).

Consequently every plan/apply now requires application_user_profile_json: the
complete, reviewed JSON from the existing private admin endpoint
GET /admin/realms/arcforge/users/profile. No supplied value means a hard input
validation failure, not an empty/default PUT. This activation input has NOT been
acquired from production here. Before migration/ordinary realm apply:

1. After installing the reviewed merged wrapper with platform-role-self, use
   `sudo -n platform-keycloak profile-schema main`.
   It accepts no URL/path/realm or extra argument, performs only the fixed
   private application profile GET using an already-held credential, and captures
   the complete raw response privately. This route requires the existing durable
   client; any lookup/authentication failure stops, never falls back. Before
   migration ONLY, the separately explicit fixed command
   `sudo -n platform-keycloak profile-schema-bootstrap main` reads the same
   application schema with the already-held bootstrap client. No inference of
   missing custody from a failed lookup, new grants or credential minting.
   The only output is the fixed private artifact path and SHA-256:
   /var/lib/platform-keycloak-profile/<raw-sha256>.json, root-owned 0600 under
   root-owned 0700. Symlink/untrusted ancestors and unsafe existing artifacts
   are refused; publication is atomic and no-replacement. Identical capture is
   idempotent. Unknown extension fields remain in the raw artifact; capture is
   not approval that the provider can manage them. Invalid JSON/non-profile
   responses and transport failures publish nothing. No user records, schema
   contents, token or credential is printed. No input delivery is changed.
   This is a SOURCE route, not an installed/live capture receipt.
   Through the authorized private identity owner, review that artifact, retain its hash and
   compare it with the pinned stock schema and deployed extension inventory.
   Do not strip unfamiliar fields or use the synthetic test fixture as live input.
2. The fixed `profile-review` operation accepts only the captured raw SHA-256
   on stdin and emits a structural receipt (attribute count, stock difference
   count and difference-path hash), never the private schema values. This is NOT
   a substitute for reviewing private extension intent. The same fixed owner now
   validates a strict, lossless supported subset of `profile.tf` and provider
   5.10.0 before either review OR adoption. A second receipt reports only fixed
   difference classes/counts, validator scalar normalization count and SHA-256
   hashes of complete baseline/protected PUT representations. Classes identify
   stock-field categories, extension-attribute count, group changes and unmanaged
   policy changes, never private names, paths or values. A one-difference count
   alone is NOT acceptance. Numeric validator integers/booleans normalize to
   strings; set ordering, empty optional containers, false multivalued and
   DISABLED policy omission are representation-only normalizations. Only the
   protected representation restricts username/email edit permissions to admin.
   The raw artifact/delivered JSON remains unchanged by this codec.

   Unknown fields, null/wrong field types, duplicate sets, double-empty attribute
   permissions (which crash the pinned provider), ambiguous validator
   strings starting `[`, annotation strings starting `{`, top-level annotation
   arrays/scalars, nested validator objects/non-string arrays, floats and JSON
   integers outside exact float64 range and non-NFC strings anywhere (keys or
   values) are refused with fixed shape codes, not
   coerced, stripped or printed. This deliberately conservative subset is narrower
   than some Terraform conversions: a refusal needs compatibility work, never
   deletion of an extension. The source codec has exact real-provider PUT proof
   against synthetic loopback stock and extended schemas, not a live schema or
   Keycloak server-acceptance receipt. Fresh drift, private extension intent and a
   reviewed full plan remain gates. After that private review, explicit
   `profile-adopt` accepts the same digest on stdin, verifies the root-private
   captured bytes/hash, and merges only `TF_VAR_application_user_profile_json`
   into BOTH existing root-0600 `plan/keycloak.env` and `apply/keycloak.env`.
   It preserves unrelated provider values, takes both established folder locks,
   rejects missing/unsafe/duplicate-key files before either replacement, writes
   each atomically, verifies both and prints only digest/receipt. It does not
   fetch credentials, call a provider, create missing provider input files or
   apply a realm. Rerun the same reviewed digest to repair interrupted partial
   placement; two separate files are not a transaction. Operator examples after
   reviewed merge/install:

   ```sh
   printf '%s\n' "$reviewed_raw_digest" | sudo -n platform-keycloak profile-review main
   printf '%s\n' "$reviewed_raw_digest" | sudo -n platform-keycloak profile-adopt main
   ```

   No installed route previously supplied this baseline: capture alone could not
   unblock a plan, and migration only merged identity fields after its apply.
   Missing provider/backend input files remain the existing credential owner
   stage; mint/place them first. A compatibility receipt is not live schema review.
   Fresh capture comparison and private review remain required before adoption
   and every apply.

   Review that exact schema as the adopted declarative baseline. Supply its JSON
   string through the existing plan AND apply input deliveries as
   TF_VAR_application_user_profile_json; preserve all unrelated provider values.
   The existing delivery parser accepts one KEY=value line, without shell
   evaluation: use compact single-line JSON as the value, not shell-quoted JSON.
   No shell access, runtime profile PATCH, automatic adoption, new credential or
   new provisioning service is introduced by this source change.
3. Require the plan to retain every known stock validator (including username
   length and IDN-homograph), first/last-name required rules and metadata group,
   plus all legitimate extensions. Only the two edit permissions may change.
   Freshly compare the live capture before apply; serialize profile changes under
   this declarative owner after adoption. A stale/incomplete supplied baseline
   cannot detect an unknown out-of-band addition by itself: review refreshed
   profile drift before every apply; do not approve unexplained deletions.

The native provider can preserve scalar validator configurations and JSON-array
validator values, and string/object annotations (including nested objects).
Numbers/booleans in validator configs use its string-map normalization; groups
are a set. Annotation arrays/numbers/booleans, ambiguous object-prefixed string
annotations, unknown fields and unsupported nested validator objects fail closed.
Profiles with any such extension require a separately reviewed compatible owner
or provider change; never delete/coerce extensions to pass this gate. This is
bounded adoption, not a claim that arbitrary future JSON can round-trip.

An administrator changing any email must reset its verification and re-prove
ownership before app admission. The Terraform roster cannot change its email
without refusing subject destruction.

New authorization integrations use the complete group_paths claim. Flat groups
remains a compatibility claim, not a safe grant name: do not grant by basename,
suffix or tenant display name. Existing customer email/domain behavior is not
changed. Inventory deployed legacy group consumers before a separate migration.

The release-only synthetic real-runtime proof is scripts/keycloak/test-profile-local.py;
see the staff application sign-in plan for invocation, evidence and its limits.
