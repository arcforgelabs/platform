# Console stack

The Platform console at `platform.arcforge.au`. The console code is in [`ui/`](../../ui/README.md); it moved
from `arcforgelabs/console` on 11 Nov 2026. This stack holds the parts that
need our keys or customer data.

```text
person -> Cloudflare Access app "Platform console"
          (login method Arc Forge sign-in, from tofu/keycloak)
       -> Worker arcforge-console: checks Cf-Access-Jwt-Assertion
          against ACCESS_TEAM_DOMAIN/cdn-cgi/access/certs and ACCESS_AUD
       -> KV CLAWS, key "claws": the claws each person may open
```

| Resource | What it is |
|---|---|
| `cloudflare_zero_trust_access_policy.signed_in` | Allows anyone who signed in through `Arc Forge sign-in`. With self sign-up on (`tofu/keycloak`, `self_registration_enabled`) anyone can make a sign-in, so the Worker shows each person only their own claws and accounts, and a new person sees none. |
| `cloudflare_zero_trust_access_application.console` | `platform.arcforge.au`, that login method only, no chooser, 8 h. Keycloak cannot push removals to Access (no outbound SCIM), so a short session makes a removed role take effect at the next sign-in. It exists before the address, so the console is never open. |
| `cloudflare_workers_kv_namespace.claws`, `cloudflare_workers_kv.claws` | Key `claws`: a JSON list of `{name, label, hostname, emails, email_domains, groups}`, one per `customers/*.yaml`, then Arc Forge's own boxes (`internal.tf`, `internal_boxes`): `{name, label, hostname, groups, account}` (the label is the address; no name is in code) under the Arc Forge account `staff_account_id`, so its Owner and Admins set each box's user list like a customer. Names and staff addresses only; no secret, and no Arc Forge support address. |

## The Worker contract (v1)

See [local agent services](agent-services.md) for the optional private bindings for Customize, Activity and Permissions.

| Name | Kind | Value |
|---|---|---|
| `arcforge-console` | Worker script | Built from `ui/` (`bundle/`), static assets from `./dist`. |
| `ACCESS_TEAM_DOMAIN` | plain var | Output `access_team_domain`. |
| `ACCESS_AUD` | plain var | Output `access_aud`. |
| `CLAWS` | KV binding | Output `claws_namespace_id`. |

Customer accounts (`accounts.tf`) add, all or none:

| Name | Kind | Value |
|---|---|---|
| `KEYCLOAK_ADMIN_ORIGIN` | plain var | `keycloak_admin_origin`: `tofu/keycloak-host` output `admin_api_origin`. |
| `KEYCLOAK_ISSUER` | plain var | `keycloak_issuer`, `https://accounts.arcforge.au/realms/arcforge`. |
| `KEYCLOAK_CLIENT_ID` | plain var | `console-accounts`. |
| `CONSOLE_ORIGIN` | plain var | `https://<hostname>`: the write guard. |
| `KEYCLOAK_CLIENT_SECRET` | secret | `TF_VAR_keycloak_client_secret` from OpenBao `secret/keycloak-customer/console-accounts-client`. |
| `KEYCLOAK_ACCESS_CLIENT_ID`, `KEYCLOAK_ACCESS_CLIENT_SECRET` | secrets | `TF_VAR_keycloak_access_client_id` and `_secret` from OpenBao `secret/keycloak-customer/admin-api-token`. |

| `STAFF_ACCOUNT_ID` | plain var | `staff_account_id` (default matches `tofu/keycloak` output `internal_account_id`): the Arc Forge account. Only with the account values. Its live members get `staff: true` on `/api/me`, and that account comes first. Invites and removals on it answer 409: the staff roster owns its members. |

Staff step-up (`step-up.tf`, var `staff_step_up`, default true):

| Name | Kind | Value |
|---|---|---|
| `STEP_UP_AUD` | plain var | The audience of the Access app on `<hostname>/api/staff/high`: login method "Arc Forge step-up" only, 15-minute session. Staff big actions (`ui/worker/staff.ts`) go there; the Worker checks this audience, an `hwk` sign-in and a Keycloak `auth_time` from the last 15 minutes. Without it the step-up paths answer 404. |

Apply `tofu/keycloak` first: it makes the "Arc Forge step-up" login method,
and with `staff_step_up = true` this stack's plan stops until that login
method exists. Before the go, prove on the real host that the console and the
step-up Access apps on one hostname each keep their own sign-in (the
step-up sign-in must not replace the console one).

Console sign-in (`signin.tf`, var `console_signin`, default false; platform#1927):

```text
customer -> Worker arcforge-console (no Access app on these paths)
         -> Keycloak client console-signin (tofu/keycloak console-signin.tf):
            code flow, PKCE S256, state, nonce
         -> sealed cookie __Host-af-signin; a Keycloak refresh every 5 minutes
staff    -> the console Access app, now only on <hostname>/api/staff
```

A Cloudflare Zero Trust seat is taken by an Access sign-in or a WARP device.
With this on, a customer who uses only the console takes no seat; the box
Access apps, WARP and the staff paths keep Access. `/api/high` (an Owner's
fresh sign-in for a box delete) never uses the Staff step-up app. The Worker asks
Keycloak with `prompt=login` and checks `auth_time` itself. Box deletion now
requires this customer flow (`box_removals` requires `console_signin` and
`order_db_bound`); the legacy Access-only deletion path is closed. Defaults
remain `console_signin = false` and `box_removals = false`. Live flag values
were not checked. See [approval boundaries](../../ui/docs/approval-boundaries.md)
for migration limits and the bounded strong-event reuse design.

| Name | Kind | Value |
|---|---|---|
| `CONSOLE_SIGNIN` | plain var | `on`. Unset: Access on every path, as before. |
| `AUTH_LIMITER` | rate limit | 20 sign-in starts or callbacks a minute per address. |

The cookie keys come from `KEYCLOAK_CLIENT_SECRET` by HKDF, one key per
cookie kind, so there is no new secret. Order: apply `tofu/keycloak` (the
`console-signin` client), then one console apply with `console_signin = true`
and the bundle that has `ui/worker/signin.ts`.

With Cloudflare Access on the whole console, Archive keeps the existing
Access session and asks for a fresh Keycloak sign-in for the same person and
box. Set `box_archive_ids` to admit new Archive requests for those boxes.
Removing a box from the list leaves Cancel Archive and Unarchive available.
While the whole Console is behind Cloudflare Access, its existing app also
covers the four Archive endpoints for the pilot box. These use the same login
policy and audience as the Console. The Worker accepts only the exact Archive
URLs with fresh Keycloak proof for the box. The staff step-up app keeps its
existing paths.
For the initial production pilot, the gateway's `place-key` accepts
the private team server ID as the only entry in `TF_VAR_box_archive_ids` in
`apply/console.env` (write `["TEAM_ID"]` with the real ID) to open the
pilot or `[]` to close it. Apply migration 0027 before the first deployment
of the Archive-capable Worker, including with the pilot closed. Install the
gateway's archive plan guard before opening the pilot.

Archive and Unarchive use the gateway's active, verified source with the
current customer file. They do not require a new order cut. Once Platform has
verified the backup and prepared the compute plan, use
`platform-tofu apply tofu/customers@box-TEAM_ID <installed gateway SHA> --approve-archive`.
The gateway shows the original server, the recovery point, and the source and
hash of the saved plan. The Archive worker gives you ten minutes to approve.
A waiting gateway update ends that review window early. Review the next plan
after the update finishes. Platform checks the backup again before it removes
the original server.

Error reports (optional):

| Name | Kind | Value |
|---|---|---|
| `SENTRY_DSN` | plain var | `sentry_dsn`: the Sentry project address for the console. Not a secret (it only lets a sender add events). Empty by default: no binding, no report leaves the Worker. Set it by pull request once the Sentry project exists. The route also needs `CONSOLE_ORIGIN`. |

The three secrets and the admin API address go into `apply/console.env` by
two fixed jobs, and live in this stack's encrypted state:
`platform-keycloak console-handoff` writes the two OpenBao paths from the
Keycloak stacks' outputs, then `platform-console account-values` (wire
`1166 console-account-values SHA`) copies them and the address to the file.
No person sees a value. Until all are set and `order_db_bound` is true, the
Worker gets none, and its account routes answer 404: the Worker writes its
audit log of account changes to the order database, so no account write runs
without it.

## Deploy the Worker

`cloudflare_workers_script.console` (`arcforge-console`) and
`cloudflare_workers_custom_domain.console` exist only when
`console_bundle_dir` is set; the address also needs `serve_hostname = true`.
Both are the default since the first deployment:
`console_bundle_dir = "bundle"` and `serve_hostname = true`. Before 14 Nov
2026 this stack was never applied. The Access app is made before the
address, so the address is never open.

```text
pull request that changes ui/
  -> scripts/console/check-bundle.sh --write: builds ui/ (pnpm install
     --frozen-lockfile, pnpm build, pnpm build:worker) and writes
     tofu/console/bundle/ (dist/ + dist-worker/index.js and its map)
  -> CI lane checks-ui rebuilds ui/ at the same commit on a GitHub-hosted
     runner and requires the same files
  -> merge, confirm the reviewed commit, then publish through GitHub Actions
```

Follow [Publish Console code before v0](../../docs/releasing.md#publish-console-code-before-v0).
The directory holds the approved files. Publishing them does not update
OpenTofu state. Check every later plan for changes to code and assets.

Routing: every path runs the Worker first; `/api/*` answers JSON, and other
paths serve assets with the single-page app fallback (`ui/README.md`, Deploy
contract).

The bundle is a build of `ui/` at the same commit (`bundle/SOURCE`). Before
11 Nov 2026 it was release v0.2.0 of the old `arcforgelabs/console` repo. A
change to `ui/` without a new bundle fails CI.

## Fixed Staff artifact bridge (#1575)

The prepared bridge separates two source identities:

- Installed code: `729428aec294faa35d6bd00f0fc326ce535700d5`.
- Console artifact: `05729bf1220179d7f5cbc37d402806f482d4619d`.

Only the exact Console plan and `0 1` apply select this bridge.
The installed adapter reads the release archive through the existing GitHub reader.
It checks main eligibility and exact-head CI before provider credentials.
It compares Console infrastructure files with the installed base.
It accepts only the pinned Worker and asset manifest.
It never extracts or runs release scripts.
The job marker and executable readers retain the installed code identity.
No global snapshot or successful-install record is created for the release.

The apply accepts only one Worker update.
It rejects other changes, drift, output changes, imports, moves and replacements.
It keeps native approval, locks, saved-plan custody and the empty second plan.
The Console state floor names the artifact commit, not the gateway code commit.

This source preparation does not install the bridge.
A separate operator cut must install only the reviewed boundary changes.
Do not run a full newer gateway role to obtain the artifact.
The repaired gateway owners, minter, claims and selectors must remain intact.
The live route needs its own admitted installation and byte checks before use.
The paid server test remains on hold.

## Credentials

Names only, `root:root 0600` on prod-forge-gateway in
`/etc/arcforge/secrets/platform/`.

| File | Contents |
|---|---|
| `plan/console.env` | `CLOUDFLARE_API_TOKEN`: Access: Apps and Policies Read, Access: Organizations, Identity Providers, and Groups Read, Workers KV Storage Read, Workers Scripts Read; Zone Read for arcforge.au. `AWS_*`: Item Read on `arcforge-platform-tfstate-console` only. |
| `apply/console.env` | `CLOUDFLARE_API_TOKEN`: Access: Apps and Policies Write, Access: Organizations, Identity Providers, and Groups Read, Workers KV Storage Write, Workers Scripts Write; Zone Read, Workers Routes Write and DNS Write for arcforge.au. `AWS_*`: Item Write on the state bucket only. |

The state holds staff addresses, so only reviewed code is planned with this
stack's keys.

`order_runner_api = true` (runner.tf) needs Access Service
Tokens Read on the plan key and Write on the apply key.

`order_db = true` (d1.tf) needs D1 Read on the plan key and D1 Write on the
apply key. The migrate job uses the apply key.

`checkout_open = true` (checkout.tf) needs Turnstile Sites Read on the plan
key and Write on the apply key (Cloudflare's own list also names these
groups Turnstile Read and Write).

One job makes the two key files, with one device approval:
`1166 order-console-key-scopes SHA`
(`platform-order-setup console-key-scopes`). First set-up (a file is not
there): it mints the token of that file with the groups of the table above
and the groups of the three switches, from the `[add_perms_file]` rows of
`docs/secrets/cloudflare-rotation.toml`, and the state key. The groups for
arcforge.au (Zone Read, Workers Routes Write, DNS Write) go on that zone
only; every other group goes on the account only, also one that Cloudflare
lets take a zone. A file that is there with only its state key (the
gateway swap of 27 October 2026 made `apply/console.env` so) gets a
`CLOUDFLARE_API_TOKEN` line from a token of its own,
`platform-console-<plan|apply>-cf`, with the same groups and no bucket group
(`mint-token --append --fields cf`); its state key stays. A token of that
name that an earlier run left with no file is revoked first, from the
gateway's address only. With both files
there, it replaces each of the two tokens with a copy that also holds the
groups of those rows, and deletes the old token. `mint-token --append`
cannot do this: it adds a line to a file, not a permission to a token. The apply env also
holds `TF_VAR_stripe_secret_key` (register row
`stripe-live-checkout-key`), `TF_VAR_stripe_webhook_secret`
(`stripe-live-webhook-secret`), `TF_VAR_checkout_price_ids` and
`TF_VAR_checkout_coupons`, placed with `place-key`
(`platform-console stripe-values` places all but the Stripe key).

## Order runner API

```text
prod-forge-gateway: platform-order-runner (calls out only)
  -> Access app "Platform console runner API" on <hostname>/api/runner
     (more specific than the console app; policy non_identity, one
     service token, row order-runner-api-service-token)
  -> Worker arcforge-console: checks RUNNER_ACCESS_AUD and that the token's
     common_name is RUNNER_CLIENT_ID (ui/worker/runner.ts)
  -> D1 CHECKOUT_DB: paid orders (checkout_orders) and runner_orders
```

`order_runner_api = true` is the default since the order runner went live, and
`false` makes none of it. The stack makes the app, the policy and the
token, gives the Worker the two values, and outputs the token as
`order_runner_api_token` (sensitive). The job `platform-console
runner-token` places it on the gateway. The routes answer 404 until the Worker also has the
D1 order database (`order_db_bound`, below).

## PlanetScale Postgres (#1909)

```text
Worker arcforge-console
  CONSOLE_PG         -> Hyperdrive arcforge-console-app    -> console_app_login_<slot>
  CONSOLE_PG_SYSTEM  -> Hyperdrive arcforge-console-system -> console_system_login_<slot>
  CONSOLE_PG_ADMIN   -> Hyperdrive arcforge-console-admin  (only while setting up)
                        -> PlanetScale "arcforge-console", Sydney, HA PS-5
```

`postgres.tf`, plan [docs/plans/planetscale-postgres.md](../../docs/plans/planetscale-postgres.md).
`console_pg_setup` is on in code (org `samuel-arcforge`, 27 Nov 2026): the
next apply makes the admin config and the four passwords. `console_pg` is
off, so the Worker stays on D1. Turn setup off 14 days after the cutover
and write that date in the cutover journal.

| Variable | Effect |
| --- | --- |
| `console_pg_setup` | The admin config (Cloudflare-managed PlanetScale credentials, needs `planetscale_organization`) and the four login passwords as Worker secrets `PG_APP_A_PASSWORD`, `PG_APP_B_PASSWORD`, `PG_SYSTEM_A_PASSWORD`, `PG_SYSTEM_B_PASSWORD`. Then the jobs `console-pg-setup`, `console-pg-count`, `console-pg-copy` and `console-pg-copy-back` work. Turn it off 14 days after the cutover. |
| `console_write_freeze` | The cutover's write freeze: plain var `CONSOLE_WRITE_FREEZE = true`. The console reads only, every write answers 503 with Retry-After, and `console-pg-copy` may write. On only for the minutes of the cutover. |
| `console_pg` | The two login configs (needs `console_pg_host`), with connection limits (app 20, system 10; admin 5). `ui/worker/data.ts` then uses Postgres. The rollback is freeze, `console-pg-copy-back`, then off (plan, Cutover). D1 stays bound. With both flags off the passwords are destroyed, and new ones need `console-pg-setup` before `console_pg` works again. |
| `console_pg_slot` | `a` (default) or `b`: which login of each scope the two configs use. Rotation: taint the idle slot's `random_password`, apply, `console-pg-setup`, then flip the slot and apply. |
| `console_pg_backups` | `backups.tf`: the nightly encrypted copy (needs `console_pg`, and the bucket `arcforge-console-pg-backups` from tofu/bootstrap). Binds `PG_BACKUPS` and the key `PG_BACKUP_KEY` (`random_bytes`, register row `console-pg-backup-key`), and the Worker's one schedule, `30 16 * * *`. The runner API's `pg/backups` lists the copies; `pg/restore` (with `console_pg_setup`) tests or loads one. |

The passwords are `random_password` in this stack's encrypted state
(register rows `console-pg-app-login`, `console-pg-system-login`; two
slots each). The
Hyperdrive configs need the console keys' Hyperdrive groups
(`docs/secrets/cloudflare-rotation.toml`, job `console-key-scopes`).

### Nightly copy

```text
16:30 UTC  Worker cron -> one REPEATABLE READ copy -> gzip + AES-256-GCM -> R2 arcforge-console-pg-backups (35-day lock)
17:30 UTC  gateway timer platform-console-pg-watch -> pg/backups + restore test -> Alloy -> Grafana
```

| Job (`1166 console-<job> SHA`) | Does |
| --- | --- |
| `pg-backups` | Lists the newest copies: names, sizes, counts, `key_id`, age. |
| `pg-restore-test` | Loads the newest copy into temporary tables and rolls back. `console-pg-restore-test-<stamp> SHA` names one copy. Needs `console_pg_backups`. |
| `pg-restore` | Loads a copy into an empty console database after `console-pg-setup` on a new database. Needs `console_pg_setup` and the write freeze. |
| `pg-backup-key` | Keeps the copy key (output `console_pg_backup_key`) in OpenBao `secret/console/pg-backup-key` as a second holder. Run it after each apply that makes or replaces the key. Prints the `key_id` only. |

If this stack's state is lost, the key is still in OpenBao
`secret/console/pg-backup-key` (each earlier version too). No person and no
job reads it back today: the recovery is a reviewed change that reads it
with the gateway's OpenBao session and gives it to a new `PG_BACKUP_KEY`.

Alerts (`tofu/grafana/console-backups.tf`): no copy in 26 hours, no good
restore test in 50 hours, the check has not run in 50 hours. A failed copy
is also a Worker error report.

Before a migration that is not add-only (a column dropped or renamed, a
required column with no default), take a fresh copy and run
`pg-restore-test` after the migration: an older copy may then be refused.

## Order database

```text
order_db = true          -> empty D1 database arcforge-console-orders (oc)
sudo -n platform-console migrate main
                         -> ui/worker/migrations in SHA256SUMS order, one
                            transaction each, receipts in d1_migrations
order_db_bound = true    -> Worker binding CHECKOUT_DB
```

Two switches, in two applies, so the Worker never sees a database without
its tables (the account audit writes to it). `order_db = true` is the default
since the order runner went live. `order_db_bound` is `true` since
the migrate job verified the pinned history. The migrate job
(`ansible/roles/gateway-runner/files/platform-console`) takes a copy of merged
main, holds this stack's lock, reads `order_database_id` with
`platform-tofu list-outputs` and refuses a history that is not the pinned
prefix. A new migration adds its line to `SHA256SUMS`; then run the job again
before the Worker release that reads the new table. The database has
`prevent_destroy`: it holds orders and payments.

## Checkout

```text
buyer (no sign-in) -> Access app "Platform console checkout (public)", bypass:
                      /buy /checkout /webhooks/stripe and the SPA's static files
                   -> Worker: exact Origin, Turnstile, rate limit 10/min per IP,
                      Stripe signature. The Stripe key sets the mode
                      (rk_live_ live, rk_test_ sandbox). Live: a locked price
                      sells to all; a draft price only with a staff grant
                      (D1 account_grants), whose coupon the Worker applies
everyone else      -> the console Access app (every /api/* route), or with
                      console_signin the Worker's own sign-in
```

On since the order runner went live, with the live
`stripe_publishable_key` of the Arc Forge Stripe account as its default.
`checkout_open = true` needs `order_db_bound`, at least one
`checkout_price_ids` entry (catalogue product name to its Stripe price,
whose `lookup_key` is that name); else the plan stops. The two Stripe values
are in the apply env only. So a hand plan with the plan env shows the two
Stripe bindings removed: that line is expected, and every other binding is
shown as it is. Without them the checkout answers 503.
`TF_VAR_checkout_price_ids` is compact JSON, no spaces:
`{"personal":"price_..."}` (the form `place-key` takes). It makes the Turnstile widget, the bypass app, and the Worker's
checkout bindings. Every document already runs through the Worker first
(#1285). The catalogue labels and price states come from
`catalogue/boxes.json`; `TF_VAR_checkout_coupons` (tofu/stripe output
`promotion_coupons`) gives the coupon of each promotion a grant can name
(tofu/stripe README, Grants and coupons). Credit top-ups require the separate configuration below. No
provisioning queue is bound: the order runner reads paid orders from D1.

## Prepaid credits

```text
credits = true -> Worker bindings CREDITS_MODE = credits_mode, CREDIT_PACKS,
                  METRONOME_CONFIG and the secret METRONOME_API_KEY
               -> ui/worker/credits.ts: /api/accounts/:id/topups and the
                  top-up branch of /webhooks/stripe (ui/docs/credits-sandbox.md)
```

`credits_mode` is `sandbox` (default: a test Stripe key, the Metronome
sandbox) or `live` (a restricted live key, `GST_TAX_RATES` and the Metronome
live key, row `metronome-live-console-key`). The Worker answers 503 when the
mode, the key and the tax rates do not agree.

For new live purchases, enable Stripe Tax and verify the Australian
registration. The Worker uses the active, inclusive AUD `credits-50` price
only to identify the credit product. It accepts versioned amounts from A$5
and calculates one fee on the whole purchase. The rate starts at 30% and
drops to 25%, 20%, 15% and 10% at A$50, A$100, A$500 and A$2,000 respectively.
Checkout creates separate tax-exclusive credit and service fee lines.
Verify the restricted key can create these lines and read expanded products.
The signed webhook validates both lines before granting only the principal
in Metronome. Retain the original catalogue and tax configuration for older
sessions. Verify the live bindings, webhook delivery and account ledger
before marking the rollout complete.

For shared production usage, set `TF_VAR_credits_mode=live` in both Console
inputs before placing the production Writer in the private Console slot.
Run `platform-console metronome-values` as Samuel with the exact active
commit. It verifies the existing shared meter, AUD currency and prepaid
rate card. It can create the fixed Prepaid credit product. It never funds
an account. Check both placements before enabling credits. Keep the mode
set to live when pausing sales. The five-ID setup below is for legacy use.

Off by default. `credits = true` (credits.tf) needs `checkout_open`, at least
one `credit_packs` entry and `metronome_config`; else the plan stops. The
packs are draft prices until Samuel locks them: the list is the
`credit_packs` output of `tofu/stripe`, as `TF_VAR_credit_packs` in both
console env files. `TF_VAR_metronome_config` (both files) is compact JSON,
no spaces:
`{"rate_card_id":"<uuid>","credit_product_id":"<uuid>","credit_type_id":"<uuid>"}`,
and from `platform-console metronome-values` (wire
`1166 console-metronome-values SHA`) two more IDs at the end:
`,"ai_product_id":"<uuid>","allowance_product_id":"<uuid>"`. That job finds
or makes the live objects by fixed name: the `router_usage` metric
(ClawRouter's `cost_micro_usd`), the products AI use, Prepaid credit and Plan
AI allowance, and the rate card "Arc Forge AUD" with AI use at our cost
(`router_aud_per_usd` A$ per US$). With the two IDs, each paid month of a
plan with `router_budget_aud_month` adds one credit of that amount for the
month, used only by AI use and before any top-up. It is the same number as
the ClawRouter stop, in the same unit. The customer never sees the amount:
the plan list says only that an AI allowance is included (Samuel, 16
November 2026: AI use is shown as a percentage of the allowance).
`TF_VAR_metronome_api_key` (register row `metronome-sandbox-console-key`) is
in the apply env only, placed with `place-key`, so a hand plan shows that
binding removed, as with the Stripe values. Without it the credits routes
answer 503. Sandbox only: live needs Samuel's order and its own change.

## Stripe Tax

`stripe_tax` (default true) gives the Worker `STRIPE_TAX = automatic`:
Checkout sessions use Stripe Tax and the billing address, so GST is charged
only to buyers in Australia (tofu/stripe README, "Stripe Tax"). The plan
list then says "+ GST in Australia ... No GST outside Australia." A live
sale that takes money needs the active Australian tax registration (the
checkout key reads it). `false`: the fixed `gst_tax_rates` on every line.

## Support desk

`support-desk.tf` (Citadel step 6, `ui/worker/support-desk.ts`): the
support desk is Chatwoot on chatwoot-1 (`tofu/chatwoot-host`). With the
console inbox's website token (`chatwoot_website_token`, by pull request,
not secret) and its identity key (`TF_VAR_chatwoot_identity_key`, only in
`apply/console.env`, register row `chatwoot-identity-key`), the Worker gets
`CHATWOOT_URL`, `CHATWOOT_WEBSITE_TOKEN` and the secret
`CHATWOOT_IDENTITY_KEY`. Then:

- a customer's console page loads the desk's chat widget, with their ID
  and its hash, so Chatwoot knows the person (identity validation);
- the page policy allows the desk's script and frame;
- `/desk-panel` may be framed by the desk only: staff see it beside each
  ticket, with the person's accounts (the staff account search, by person
  ID, read only).

The token binds the desk's address and the token; the key binds only
when it is set, so a hand plan from `plan/console.env` shows only that
binding left out. The Worker turns the widget on only with all three.
Without the token: no widget, no desk page, and the page policy as before.
The key comes from the inbox's settings in Chatwoot:
`scripts/gateway/place-copied apply/console.env TF_VAR_chatwoot_identity_key`.

### Private support drafts

The [support runtime](support-runtime.tf) is off by default. It binds an
existing private Worker named `arcforge-support-broker` through the default
RPC entrypoint. This stack does not create the broker, its job store, the
connector Access application or the staff OpenClaw installation.

Before activation, verify the following in the reviewed deployment.

- Apply the support schema through D1 0053 or PostgreSQL 29 on the active
  database before the new Worker. Enable the account routes, staff account,
  step-up and the [Platform API inbox](#chatwoot-cloud-ticket-bridge).
- Verify the broker implements the [staff draft RPC](../../ui/worker/routes/support-draft.ts)
  and [connector claim and completion](../../ui/worker/connector-api.ts)
  contracts. Keep the broker private and check revision invalidation.
- Install the reviewed plugin on one registered staff box with an isolated
  OpenClaw agent. The box ID and the agent ID are separate identifiers.
  Verify its Access service identity maps to that box in `box_connectors`.
  Review the dedicated connector Access policy and all existing registrations.
  Setting `CONNECTOR_ACCESS_AUD` enables the existing connector API too.
  Use the connector application's audience, never the staff or console audience.

Use the admitted gateway placement route with the same compact JSON for
`TF_VAR_support_runtime` in `plan/console.env` and `apply/console.env`.
The five fields are non-secret. The broker name is fixed in source.

| Field | Worker binding | Value |
| --- | --- | --- |
| `connector_access_aud` | `CONNECTOR_ACCESS_AUD` | Dedicated Access app audience, 64 lowercase hex characters |
| `portal` | `SUPPORT_DRAFT_PORTAL` | Published Chatwoot Help Center portal slug |
| `locale` | `SUPPORT_DRAFT_LOCALE` | Published article locale |
| `agent_id` | `SUPPORT_DRAFT_AGENT_ID` | Canonical OpenClaw agent ID configured on the plugin |
| `box` | `SUPPORT_DRAFT_BOX` | Unique box ID in the staff account inventory |

Keep account and bridge credentials in their existing apply-only slots.
All five text bindings and the `SUPPORT_RUNTIME` service binding are omitted
when the required credentials are absent. A read-only plan without those
credentials cannot demonstrate activation. Review the intended six bindings
against the approved cut and verify the resulting names and service target
without displaying secret values.

After deployment, a staff administrator with fresh step-up can connect the
configured box through `PUT /api/staff/high/support-agent` with the box ID
in the `agent` field. Verify a synthetic ticket in an approved test inbox
produces one private draft and no public reply. Check that an unrelated
connector cannot claim the job. To disable, disconnect first through
`DELETE /api/staff/high/support-agent`, set both runtime inputs to `null`,
then deploy and verify removal of the six bindings. The separate bridge
and any previous notes remain. Coordinate the loss of connector access
with other users of that application.

### Chatwoot Cloud ticket bridge

The bridge runs with or without the website widget. Start with the Platform API
inbox. Add the email and Twilio inbox IDs to `chatwoot_bridge.inbox_ids`
as each channel is ready for testing.

1. In Chatwoot Cloud, go to **Settings → Inboxes → Add Inbox → API**.
   Create the Platform inbox, leave its optional callback URL blank, and assign
   the support seat. The account webhook in step 3 handles conversation events.
   Record the numeric account and inbox IDs for `account_id` and
   `platform_inbox_id`. Also include the Platform inbox ID in `inbox_ids`.
   [API inbox guide](https://app.chatwoot.com/hc/user-guide/articles/1677839703-how-to-create-an-api-channel-inbox)
2. Open the API inbox's **Configuration** tab as an administrator.
   Require HMAC verification and use the HMAC key from that section for
   `TF_VAR_chatwoot_bridge_platform_identity_key`. Use the support seat's
   profile access token for `TF_VAR_chatwoot_bridge_api_token`.
   [API inbox Configuration source](https://github.com/chatwoot/chatwoot/blob/develop/app/javascript/dashboard/routes/dashboard/settings/inbox/settingsPage/ConfigurationPage.vue#L350-L378)
3. In **Settings → Integrations → Webhooks**, add the account webhook at
   `https://<console-hostname>/webhooks/chatwoot`. Select
   `conversation_created`, `conversation_status_changed`, `message_created`
   and `message_updated`. Save the webhook to get its signing secret for
   `TF_VAR_chatwoot_bridge_webhook_secret`.
   [Account webhook guide](https://app.chatwoot.com/hc/user-guide/articles/1677693021-how-to-use-webhooks)
4. Use the installed gateway key placement tool to store each Cloud credential
   in the apply-only console environment. Copy one value at a time from
   Chatwoot and run `scripts/gateway/place-copied apply/console.env NAME` with
   its matching name from steps 2 and 3. See the [secret register](../../docs/secrets/register.toml).
   Send the compact, non-secret JSON for `TF_VAR_chatwoot_bridge` through
   standard input to the installed `place-key` command for both
   `plan/console.env` and `apply/console.env`. Include `account_id`,
   `inbox_ids` and `platform_inbox_id`. The gateway uses the default
   Chatwoot Cloud origin. Use the value `null` to turn the bridge off.
   The gateway requires its existing staff approval for these input changes.
   Apply database migrations through `0041` before enabling the bridge, then
   apply the console configuration. Start live test traffic after the Worker
   has the signing secret. The Worker verifies signed deliveries, keeps retry
   fingerprints for 24 hours and processes the durable queue every minute.
   When the queue has spare capacity, it rechecks the longest-waiting linked
   conversation it last reconciled at least 15 minutes ago.
5. Check a signed-in request and an OpenClaw request. Verify each appears in the
   API inbox under its expected contact. Verify staff replies, closure and
   reopening in both systems. For an email or SMS request, generate a code from
   the Chatwoot panel or Staff → Tickets. Send the code in that conversation and
   redeem it from the intended account's Support page. If the contact's email
   address or number changed since issuance, generate a fresh code.
6. If using the Chatwoot dashboard app, point it at
   `https://<console-hostname>/desk-panel`. If the panel asks you to open
   Platform in a new tab, follow the link. Paste the Chatwoot conversation
   link in **Staff → Tickets** to generate the code after staff sign-in.
7. In **Staff → Tickets**, open a queued or held request in Platform to reply
   while Chatwoot sync is delayed. The list shows requests still queued after
   15 minutes. For an uncertain send, check the linked Chatwoot conversation
   or contact before retrying. Platform checks for a receipt again before
   it queues another attempt.

Platform checks the API inbox's verification setting and the contact's verified
identity on each ticket sync. If either check fails, continue the existing
request in Platform Support. For future requests, restore verification before
using the Chatwoot inbox again.

#### Support email

Use a dedicated customer mailbox or route in Google Workspace. Keep the staff
identity documented in [Support access](../../docs/support-access.md) out of
the customer inbox.

Connect the dedicated Workspace mailbox directly to Chatwoot if Google
handles both incoming mail and replies. For the SendGrid route, forward only
the dedicated customer address to the forwarding address from the Chatwoot
email inbox settings. Check SendGrid Sender Authentication for the exact
domain of the support address. The marketing sender under `news.arcforge.au`
covers marketing mail. Configure custom SMTP on the support inbox with
`smtp.sendgrid.net`, port `587` with STARTTLS, username `apikey`, and a dedicated
Mail Send key as the password.
[Chatwoot email inbox guide](https://www.chatwoot.com/blog/better-email-tables-forwarding-quoted-text-and-subjects)
[SendGrid SMTP guide](https://www.twilio.com/docs/sendgrid/for-developers/sending-email/integrating-with-the-smtp-api)
[SendGrid sender authentication](https://www.twilio.com/docs/sendgrid/api-reference/senders)

Send an email link code only to the intended contact address. In Chatwoot,
check the reply's To field and clear Cc and Bcc before sending the code.
Platform checks Chatwoot's reply record and rejects a code if the same code was also
addressed to someone else or forwarded in the thread. Issue a fresh code after
a misdirected reply. Wait until any code has been redeemed or expired before
emailing a Chatwoot transcript, since transcript deliveries do not appear in
the thread. Customer history uses the verified contact's recipient address
for outgoing messages and Chatwoot's recorded reply address for incoming
messages. Chatwoot uses the incoming Reply-To header before From.

After a customer links an email or SMS conversation, the Worker holds the sync
if it sees the destination change. Start a new conversation and verify the new
destination with a new link code. Avoid switching an existing conversation to
another customer and back, since the Chatwoot snapshot exposes the current
destination. A hold stops later sync jobs and leaves existing Platform replies
available in Staff → Tickets. A Chatwoot write already in flight can finish.
The console stack retains its destination key in encrypted state
even when the bridge is disabled. Keep the key when rotating Chatwoot credentials.

For the live check, send a fresh email from a test mailbox, redeem the link code
in the intended Platform account, and confirm the subject and first message
appear on its Support page. Reply from Chatwoot, verify delivery to the mailbox
and visibility on the ticket, and check that DMARC passes on the reply. Then
close the ticket. Reply to the same email
thread from the test mailbox and verify the existing ticket reopens. Confirm a
staff-only note and a staff forward are both absent from the customer history.

#### Twilio support number

After Twilio approves the registration, complete the number purchase and
messaging setup. Check that the same Australian mobile number has Voice and
two-way SMS active. In Chatwoot, connect it as a Twilio SMS inbox and enable
Voice Calling on that inbox. Copy the Voice URL into both the Twilio number's
incoming voice settings and the TwiML App. Copy the Status Callback URL into
the number's voice status callback field. Check the number's incoming
messaging callback against the URL in the SMS inbox configuration. Verify
that both channels reach the support seat.
[SMS setup](https://app.chatwoot.com/hc/user-guide/articles/1677846958-how-to-setup-an-sms-channel)
[Twilio Voice setup](https://app.chatwoot.com/hc/user-guide/articles/1779871614-connecting-twilio-voice-channel)

Leave **Lock to single conversation** off for the Twilio SMS inbox. After
staff resolve an SMS conversation, a new text starts a new conversation.
Send a fresh link code in that conversation if the customer wants the new
request in Platform Support. To continue a closed request, the customer can
reply inside the existing Platform ticket. Staff can also reopen the original
Chatwoot conversation before the customer texts again.
[Chatwoot inbox settings](https://app.chatwoot.com/hc/user-guide/articles/1677492191-adding-inboxes)

On the inbox's **Calls** tab, set **Ring one agent at a time** and set the
missed-call wait to 30 seconds. Leave wrap-up off for launch. If hours are
configured, turn on **Apply business hours to calls** and set the after-hours
message. Use the Chatwoot agent for every live call at launch.
[Chatwoot call routing](https://www.chatwoot.com/blog/twilio-calls)

| Live check | Expected result |
| --- | --- |
| Send an SMS and reply from Chatwoot | Each message arrives at the other end. The customer can link and see the request in Platform Support. |
| Resolve the SMS conversation, then text again from the same test phone | Chatwoot creates a separate conversation. The earlier Platform ticket stays closed. The new conversation can be linked with a fresh code. |
| Call from a first test phone | The seat can answer in Chatwoot and the call appears in its conversation. |
| Dial from a second phone while the seat is busy, then end the first call before 30 seconds | The second caller hears hold music. Chatwoot rings the seat as soon as it is free. |
| Dial again while the seat stays busy for 30 seconds | The second caller hears the missed-call message. Staff can call back from Chatwoot and reach that phone. |
| Call with the seat offline during service hours | The missed-call message plays without waiting 30 seconds. |
| Call outside scheduled hours, if enabled | The after-hours message plays and the seat does not ring. |

After SMS and human call checks pass, pilot OpenClaw SMS replies and check
that human takeover stops bot replies, including a reply already being
prepared. Test live OpenClaw voice and transfer to the human seat in a
separate private pilot. Keep the public number on the human call flow.

## Apply

Reserve stack changes for separately reviewed infrastructure work. Verify
sign-in, the state bucket, state key and scoped credentials first. Stop if
the plan would overwrite the live Worker or assets. Keep the gateway
approval and journal for infrastructure. Never use a stack apply to retry
a failed code release.

### Fixed listing only

Use the installed Haven operator route `console-list-HAVEN_ID <main SHA>`.
Replace `HAVEN_ID` with the exact Haven box ID from private inventory.
It requires Samuel's YubiKey approval for the exact command.
The job adds the source record to the refreshed list and preserves the other entries.
It applies only the inspected saved plan for the existing `claws` KV value.
The job checks the list and verifies that the deferred full-plan effects did not change.
Its receipt records a partial listing only. The full Console release marker does not move.
Worker, Access, and other inventory changes stay deferred.

## Tests

```bash
tofu -chdir=tofu/console init -backend=false && tofu -chdir=tofu/console test
python3 -I scripts/console/test-migrations.py
python3 -I ansible/roles/gateway-runner/tests/test-platform-console.py
python3 -I ansible/roles/gateway-runner/tests/test-platform-console-listing.py
```

### Embedded claw payment

stripe_publishable_key is an optional non-secret pk_test_/pk_live_ value
bound as STRIPE_PUBLISHABLE_KEY when checkout is open. Without a matching-mode
key, new embedded purchases fail closed. The deployment/configuration owner must
verify the same Stripe account and run migration 0008 with console-migrate
first. Every document is Worker-first, so initial routes and SPA payment
navigation receive that policy. The default is the live key of the Arc Forge
Stripe account, read next to the restricted key `platform console checkout`
(Deploy #1294); Samuel chose live with no sandbox step (13 Nov 2026). See
[the authenticated checkout contract](../../ui/docs/checkout-test-mode.md#authenticated-embedded-claw-purchase-1280)
for recovery, legacy reconciliation and the remaining activation gates.

## Box online light

The console shows a box as online, offline or unknown from that box's own
status series in Grafana (`ui/worker/box-status.ts`). Every managed box
(unless its customer file sets `box_status: false`) runs Alloy with
`ansible/roles/security-agent/files/alloy/status.alloy`: two series a minute,
`up` and the Gateway's `/healthz` probe, label `box`, `collector="alloy-status"`.
The Worker reads them with `BOX_STATUS_READ`, a tofu/grafana token that can
read only those series (register row `box-status-read`).

Order: the grafana apply makes the token and the boxes' push tokens; then
`sudo -n platform-console box-status-values <main SHA>` places
`TF_VAR_box_status_read` in `apply/console.env`; then a console apply binds
it. Then a role run on each box (`platform-customer-gateway users <box id>`,
the `config` tag) installs Alloy. Without the token, or for a box with no
series, the console shows status unknown, never a false offline.

## Target 2 temporary peer connection

Omit `target2_pair` outside the approved trial. No route is active by default.
Before activation verify both reviewed outbound clients, the private gateway
reservation and stop checks, the exact Worker export, and the absence of a
prior class or migration on this script. The first migration assumes no prior
migration tag. Stop on drift. Use a reviewed plan for each phase and the same
order, hold and candidate throughout.

1. Use `connect` only with the matching prepaid settings and timer. Verify the
   dedicated one-hour box policy, audience, four bindings and single active
   Worker version. Only the gateway may deliver the sensitive output to the
   specific test client. Never print it. Test that a browser and unrelated
   service cannot join. The gateway must check its own funded grant and
   identity before every request.
2. On completion or failure stop dispatch and both clients, then remove only
   the test host through Platform. Preserve the final archive. Reconcile usage.
   Set `payg_test` to null and use `disconnect`. Confirm no trial bindings or
   box Access policy, token, output or connected peers remain. Never remove
   the runner Access application.
3. Only after reviewed removal authority and confirmation the ephemeral
   namespace has no stored data, use `retire` to delete just `Target2Pair`.
   Verify the retired migration and no other change. Return the option to
   null after reconciliation. Never replay a migration after a lost receipt.
