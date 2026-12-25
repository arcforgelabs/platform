# Feature checklist

Each thing a customer can do, where it lives, where its data comes from and
which test owns it. Update this table in the same pull request that adds or
changes a feature. Proof rules:
`docs/proof-standard.md`.

State:

- **Live:** works in production with real data.
- **Demo:** the page is built and tested with synthetic data. Its data route
  does not exist yet. In production the page says "… is not connected yet".
- **Planned:** not built.

## Sign-in (accounts.arcforge.au, Keycloak theme `arcforge`)

| Feature                              | Page (`theme/src/login/`)                | Owner test                                                                              | State               |
| ------------------------------------ | ---------------------------------------- | --------------------------------------------------------------------------------------- | ------------------- |
| Sign in with password                | Keycloakify `Login` + `Template.tsx`     | `e2e/sign-in.spec.ts`                                                                   | Live¹               |
| Set up a one-time code (first time)  | `pages/LoginConfigTotp.tsx`              | `e2e/sign-in.spec.ts` (wrong code refused, right code works)                            | Live¹               |
| Sign in with a one-time code         | `pages/LoginOtp.tsx`                     | `e2e/sign-in.spec.ts`                                                                   | Live¹               |
| Save recovery codes                  | `pages/LoginRecoveryAuthnCodeConfig.tsx` | `e2e/sign-in.spec.ts`                                                                   | Live¹               |
| Sign in with a recovery code         | `pages/LoginRecoveryAuthnCodeInput.tsx`  | `e2e/sign-in.spec.ts`                                                                   | Live¹               |
| Add a passkey (one per device)       | `pages/WebauthnRegister.tsx`             | `e2e/passkey.spec.ts` (second device adds its own)                                      | Live¹               |
| Leave set-up with Cancel (app asked) | `pages/LoginConfigTotp.tsx`              | `e2e/app-actions.spec.ts`                                                               | Live¹               |
| Sign in with a passkey               | Keycloakify `Login` (passkey autofill)   | `e2e/passkey.spec.ts`                                                                   | Live¹               |
| Land on the console after sign-in    | console `/`                              | `e2e/sign-in.spec.ts`, `e2e/passkey.spec.ts`                                            | Live¹               |
| Reset a forgotten password (asks for the code too) | `pages/LoginResetPassword.tsx`  | `e2e/account-security.spec.ts` (Mailpit catches the email)                              | Live¹               |
| Check email                          | `pages/LoginVerifyEmail.tsx`             | `e2e/app-actions.spec.ts` (asks before it sends); the email itself needs a mail catcher | Live¹               |
| Make a sign-in (self sign-up, "Buy a box" link) | `pages/Register.tsx`, then Keycloak's set-password and email check | `e2e/sign-up.spec.ts` (Mailpit catches the email) | Planned²            |
| Choose an organisation               | `pages/SelectOrganization.tsx`           | none yet: needs an organisation in the test realm                                       | Live¹               |
| Change password, add or remove code apps, passkeys, recovery codes | Keycloak's own account page, Signing in (steps use this theme) | `e2e/account-security.spec.ts`                                     | Live¹               |
| Turn two-step sign-in off (their choice) | Keycloak's own account page, Delete      | `e2e/account-security.spec.ts`                                                          | Live¹               |
| Account pages (profile, sessions)    | Keycloak's own account console           | none                                                                                    | Live¹ (stock theme) |

¹ Live once `prod-keycloak` runs with this theme.
² Off until a Deploy record sets `self_registration_enabled` in `tofu/keycloak`,
after `tofu/edge-rules` puts a managed challenge on the sign-up pages.
The sign-in tests run on a real Keycloak 26.8.1 with a realm that copies
`tofu/keycloak` (see `e2e/README.md`).

## Platform console (platform.arcforge.au)

| Feature                                 | Page and route                       | Data route (Worker)                  | Owner test                                                  | State   |
| --------------------------------------- | ------------------------------------ | ------------------------------------ | ----------------------------------------------------------- | ------- |
| Only signed-in people get data          | every `/api/*`                       | Access token check                   | `worker/access.test.ts`, `worker/index.test.ts`             | Live    |
| Signed out: reload once, then say so    | `/401`                               | any `/api/*` 401                     | `src/lib/session.test.ts`                                   | Live    |
| Pages block framing and outside scripts | every path                           | Security headers (CSP)               | `worker/index.test.ts`                                      | Live    |
| See and open my agents                  | Agents, `/`                          | `/api/me/claws` (KV `claws`)         | `worker/claws.test.ts`, `src/features/claws/index.test.tsx` | Live    |
| Export an agent (every plan)            | Agents, `/` → Export                 | stock `openclaw backup create` | `src/features/claws/index.test.tsx` | Demo |
| Find an agent; cards or a list         | Agents, `/` → search, view switch    | none (the view stays on this device) | `src/features/claws/index.test.tsx`                         | Live    |
| Create an agent                         | Agents, `/` → Create agent           | the Buy page, `/buy`                 | `src/features/claws/index.test.tsx`                         | Live    |
| Manage backups for one agent | Agents → More → View backups | `/api/backups` and backup routes | `src/features/backups/index.test.tsx` | Live backup controls; restore through Support |
| Import an archive into a selected agent | Agents → Import agent | `/api/claws/:box/import` | `src/features/backups/index.test.tsx` | Requires archive storage |
| See, open and answer support tickets | Support, `/support` | `/api/accounts/:id/tickets` (routes/tickets.ts) | `src/features/support/index.test.tsx`, `worker/routes/tickets.test.ts` | Live after Deploy |
| Attach a PDF or text file to a support reply | Support, `/support` | `/api/accounts/:id/tickets/:t/files` (support-files.ts) | `src/features/support/ticket-files.test.tsx`, `worker/routes/ticket-files.test.ts` | Built, off: needs a scanner ([support files](support-files.md)) |
| Set what an agent may do with support tickets from chat | Agents → More → Ticket access | `/api/claws/:box/ticket-access`; the agent uses `/api/connector/tickets` (connector-tickets.ts, hooks into the box connector) | `src/features/claws/ticket-access.test.tsx`, `worker/connector-tickets.test.ts` | Built, not live |
| See the team and who opens which agent  | Team, `/team`                        | `/api/accounts/:id/team` (Part 2 below) | `src/features/team/index.test.tsx` | Built, not live |
| Preview an invite with agent access     | Team, `/team`                        | demo cache only; real grants deferred | `src/features/team/invite.test.tsx`                         | Demo    |
| See model use against the plan          | Usage, `/usage`                      | `/api/usage` (ClawRouter)            | `src/features/usage/index.test.tsx`                         | Demo    |
| See plan, invoices; manage billing      | Billing, `/billing`                  | `/api/billing` (Stripe portal)       | `src/features/billing/index.test.tsx`                       | Demo    |
| Preview who pays for model use          | Billing, `/billing` → Model settings | `/api/model-settings` read; demo writes only | `src/features/billing/model-settings.test.tsx`       | Demo    |
| "Not connected yet" for a missing route | every Demo page                      | 404 from the Worker                  | `src/components/page.test.tsx`                              | Live    |
| Open sign-in and security settings      | Sign-in and security, `/settings/security` | `/api/me` `accountsUrl` (`ACCOUNTS_URL`) | `src/features/settings/security/index.test.tsx`        | Live    |
| Know Arc Forge staff; open the Arc Forge account first | profile menu, Team | `/api/me` `staff` (`STAFF_ACCOUNT_ID`) | `worker/index.test.ts`, `worker/routes/team.test.ts` | Built, not live |
| Suggest two-step sign-in, with Skip      | Agents, `/`                           | `/api/me` `accountsUrl`              | `src/features/claws/index.test.tsx`                         | Live    |
| Change the theme on this device         | Appearance, `/settings/appearance`   | none (browser only)                  | `src/features/settings/appearance/appearance.test.tsx`      | Live    |
| Sign out                                | profile menu                         | `/auth/sign-out`                      | `worker/sign-out.test.ts`, `worker/routes/me-account.test.ts` | Live    |
| Sign out after 1 hour with no use       | every page                           | `/api/session` (`worker/session.ts`)  | `worker/session.test.ts`, `src/lib/session.test.ts`         | Built, not live |

### Customer accounts

#### Agent names

The Create agent form accepts an optional name. A blank field lets Platform
pick an OpenClaw-themed name and save it with the order. New managed Gateways
use OpenClaw's default `main` ID and set the display name through
`openclaw agents set-identity`. Existing Gateways take their agent ID from
their saved roster or import record.

Owners and admins can edit the name on the Agents card. Platform shows the
current name while the Gateway applies the request. On a Gateway with the
Arc Forge connector enrolled, a name saved in OpenClaw also updates the
Platform card and account's agent list. Until enrollment, the card edits
the Platform name. In OpenClaw chat, ask to change this
agent's display name and approve the saved change if OpenClaw asks.
Settings → Agents → Overview → Identity is the direct OpenClaw editor.

Roles are read live from Keycloak (`worker/authz.ts`, `worker/keycloak.ts`).
Every write passes the write guard: the console's own origin, JSON, at most
8 KB. Each part adds rows to its own table.

#### Accounts (Part 1, `worker/routes/accounts.ts`)

| Feature | Page and route | Data route (Worker) | Owner test | State |
| ------- | -------------- | ------------------- | ---------- | ----- |
| Buy my first box, which makes my account (no account is made on its own) | every page, while I have no account (`features/onboarding`) | `GET`/`POST /api/orders`, `GET /api/orders/:id`; the first paid invoice makes the Keycloak Organization (Owner after the email link) | `worker/routes/accounts.test.ts`, `worker/checkout.test.ts`, `src/features/onboarding/index.test.tsx` | Built, not live |
| Buy at a granted discount (a waived price or a deal is a Stripe coupon; staff give the account a grant, and the checkout applies it; no code is typed) | Console buy page, then the Stripe checkout page; staff: read `GET /api/staff/accounts/:id/grants`, change `PUT`/`DELETE /api/staff/high/accounts/:id/grants/:sku` after the YubiKey step-up (no page yet) | D1 `account_grants` + `account_audit`; Stripe session `discounts`; a fully waived order asks for no card and its A$0 first invoice is paid, so the order completes like any other. Live: a draft price sells only with a grant | `worker/checkout.test.ts`, `worker/routes/grants.test.ts` | Built, not live |
| Buy a box for my account (Owner only) | `/accounts/$account/buy` | `GET`/`POST /api/accounts/:id/orders` (Stripe test checkout, order names the account and buyer) | `worker/routes/accounts.test.ts`, `worker/checkout.test.ts`, `src/features/onboarding/buy-box.test.tsx` | Built, not live |
| Delete a paid box and stop its bill (Owner only; type the box ID again, sign-in less than 10 minutes old; backups stay 30 days) | Agent card menu, Delete box | `POST /api/high/claws/:box/removal {confirm}` (step-up Access app), `GET /api/claws/:box/removal`; the order runner pulls `GET /api/runner/removals` | `worker/routes/removals.test.ts`, `src/features/claws/index.test.tsx` | Built, not live: turned on by `tofu/console` `box_removals` after the order runner's Stripe key gets Subscriptions write (platform#819) |
| Grow a paid Team box to a bigger size (Owner only; up only; the rest of the month is charged now; the box restarts once) | Agent card menu, Resize box | `GET` and `POST /api/claws/:box/resize {sku}`; the order runner pulls `GET /api/runner/resizes` | `worker/routes/resizes.test.ts`, `src/features/claws/index.test.tsx` | Built, not live: no size is on sale until Samuel locks a price and `tofu/console` `box_resizes` names it (platform#814) |

#### Team (Part 2, `worker/routes/team.ts`)

| Feature | Page and route | Data route (Worker) | Owner test | State |
| ------- | -------------- | ------------------- | ---------- | ----- |
| My accounts and my live role in each | every page | `/api/me` `accounts` | `worker/index.test.ts`, `e2e/accounts-directory.spec.ts` | Built, not live |
| See the team: a User sees names and roles; Owner and Admin also see addresses, box places and open invites | Team, `/team` | `GET /api/accounts/:id/team` | `worker/routes/team.test.ts`, `src/features/team/index.test.tsx` | Built, not live |
| Invite, send again, take back (Owner, Admin) | Team, `/team` | `POST /api/accounts/:id/invites`, `POST …/invites/:inviteId/resend`, `DELETE …/invites/:inviteId` | `worker/routes/team.test.ts`, `e2e/accounts-directory.spec.ts` | Built, not live |
| Change a role (Owner only; the last Owner stays) | Team, `/team` | `PUT /api/accounts/:id/members/:uid/role` | `worker/routes/team.test.ts`, `src/features/team/role.test.tsx`, `e2e/accounts-directory.spec.ts` | Built, not live |
| Remove a person (Admin: Users only; Owner: anyone) | Team, `/team` | `DELETE /api/accounts/:id/members/:uid` | `worker/routes/team.test.ts` | Route checks built; removal waits on a decision |
| Every change writes an audit row | none | D1 `account_audit` (`migrations/0003_account_audit.sql`) | `worker/audit.test.ts` | Built, not live |

#### Boxes (Part 3, `worker/routes/boxes.ts`)

| Feature | Page and route | Data route (Worker) | Owner test | State |
| ------- | -------------- | ------------------- | ---------- | ----- |
| See the account's boxes; Owner and Admin also see each box's users | none yet | `GET /api/accounts/:id/boxes` (KV `claws` + Keycloak box groups) | `worker/routes/boxes.test.ts` | Built, not live |
| Let a person use or administer a box, or take it away | none yet | `PUT`, `DELETE /api/accounts/:id/boxes/:boxId/users/:uid` | `worker/routes/boxes.test.ts` | Built, not live |
| See and open the Arc Forge sign-in boxes I am on | Claws, `/` | `/api/me/claws` (KV `claws` + Keycloak box groups) | `worker/index.test.ts` | Built, not live |

