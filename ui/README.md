# Arc Forge Platform console

The Platform console for Arc Forge (upstream OpenClaw Enterprise uses the same
name for its web app that manages many Agents). A customer signs in once and sees every
claw (OpenClaw gateway) they can use, as cards.

This folder came from the `arcforgelabs/console` repo on 11 November 2026
(its commit `a4cc7a2`). The older history and the releases v0.1.0 to v0.3.0
stay in that repo. The root [AGENTS.md](../AGENTS.md) rules apply here, and
`tofu/console` deploys this code.

Address: `platform.arcforge.au`. Account pages live at `accounts.arcforge.au`
(the self-hosted Keycloak sign-in service).

## Combined local console

For everyday testing with the installed [agent gateways](../scripts/agent-lab/README.md)
and [Chatwoot kit](../scripts/support-lab/README.md), use one console at
[127.0.0.1:32886](http://127.0.0.1:32886/). From the repository root run

    wsl -d Ubuntu -u root -- bash ui/preview

On Ubuntu x86-64 with systemd use `sudo bash ui/preview`. Running
`sudo bash scripts/support-lab/lab` selects the same combined setup.
Use synthetic data only. The launcher starts local Chatwoot and OpenClaw,
checks signed profile controls, tickets and templates, and retains the
Support Lab PostgreSQL database. After edits, rebuild with
`sudo bash scripts/support-lab/lab full-preview` if Chatwoot is running.
Stop both kits with `sudo bash scripts/support-lab/lab stop` and
`sudo bash scripts/agent-lab/lab stop`.

Local and production use the same TypeScript and Vite build from this checkout.
Keep layouts and feature logic in shared source. Reserve console-preview mode
for local services such as simulated payment, template and desktop flows.
The local HTTP harness loads selected Worker routes with fixture identities
and provider bindings. It does not exercise production login or edge routing.
Build the deployable bundle separately with `scripts/console/check-bundle.sh --write`.
The launcher never deploys or reads production credentials.

### Edit and verify

Use the same launcher from the repository root. On Windows prefix the commands
with `wsl -d Ubuntu -u root --`. Use only a trusted checkout on an isolated
development machine. Do not provide production keys or customer data.

| Command                                     | What it exercises                                                                                                                             |
| ------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- |
| `bash ui/preview --refresh`                 | Rebuild browser assets on the running combined console. Reload port 32886. Does not reload Worker code or run TypeScript.                     |
| `bash scripts/support-lab/lab full-preview` | Rebuild the combined console after Worker, fixture or dependency changes.                                                                     |
| `bash ui/preview --verify`                  | Refresh the running full lab, check real local Chatwoot drafts and ticket isolation with synthetic records, then run the candidate rehearsal. |
| `bash ui/preview --candidate`               | Build the working UI and Worker with production settings and run the release browser test. Stage new files before testing to match CI inputs. |
| `bash ui/preview --interactive`             | Run the candidate check and keep it open for manual sign-in. Use a fresh browser profile at the printed URL, then Ctrl+C to clean up.         |
| `bash ui/preview --release`                 | Test the exact bundle, realm source and image pins from HEAD with the current rehearsal. Uncommitted app edits are excluded.                  |

The [release workflow](../.github/workflows/console-release-staging.yml) and
local launcher run the same [services](../scripts/console/release-services)
and [browser checks](e2e/release-staging.mjs). Use Docker on Linux or root
Podman on WSL with systemd, socat, nsenter and nc. Install git, curl, jq,
openssl, tar, xz, flock and Chromium system dependencies. For a Windows
checkout on WSL, Git for Windows must be on PATH. Leave loopback ports
4173 and 8089 free. The rehearsal creates a temporary Keycloak realm on
PostgreSQL, two users and a disposable Ubuntu container. Miniflare serves
the Worker with isolated inventory in KV. The test exercises account
membership, other-user denial and session clearing. It does not test the
Cloudflare Access edge or call the combined lab's provider adapters.
The temporary origin keeps release authentication separate from the demo
identity selector. No command deploys.

### Billing sandbox

On this Windows lab, `bash ui/preview` starts the installed private billing
service with the full console. Use North Shore as owner at
[Billing](http://127.0.0.1:32886/billing?account=c7k2mq). Check the sandbox
notice before using a Stripe test card. The fixed A$50 pack adds applicable
tax at Checkout. The local statement uses the actual paid test invoice and
Metronome balance. Use `wsl bash ui/preview --charge-claw-day` for a real
sandbox deduction with a synthetic event. Chart data remains synthetic.

The [installation and test guide](../scripts/support-lab/billing.md) covers
the private service. Machines without it keep the offline fixtures.

#### Read-only provider check

Run `node --test e2e/billing-sandbox.test.mjs` from ui for the offline guards.
For a separate private runner with frozen dependencies and verified sandbox
bindings, run `node e2e/billing-sandbox.mjs --read-only`. Inject only the
dedicated Stripe test key (`TEST_STRIPE`), expected account
(`BILLING_SANDBOX_ACCOUNT`) and sandbox Metronome token (`TEST_METRONOME`).
Never supply these to PR code or the preview. The check verifies the Stripe
account and pinned active Metronome rate card. Checkout, webhook delivery
and credit changes require the [isolated credit rehearsal](worker/billing/credit-sandbox.md).

## Optional lightweight console

Run `bash ui/preview --lightweight` on Linux or prepend `wsl -d Ubuntu --`
on Windows. Open [the lightweight preview](http://127.0.0.1:32883/).
The first run needs curl, tar, xz, flock and network access to Node and npm.
The script checks the Node and pnpm downloads, uses the frozen dependency lock
and builds in the Linux user cache. It needs no cloud credentials.
It uses the code in your checkout. After a pull or edits, stop with Ctrl+C
and rerun. Unchanged inputs reuse the build. No Git operations run at startup.

For native Windows lab servers, run `wsl -d Ubuntu -- bash ui/preview --export`
from the repository root. This copies the same pinned preview build into
`ui/dist-local`. Standard and Agents servers share those files. Support Lab
uses the same build recipe in its isolated Linux cache. Restart each server
after fixture changes. The production bundle uses a separate `dist` directory.

Use `--check` instead of `--lightweight` to run the fixture and HTTP checks and exit. Stop the server
first or set PORT to another free port. The default database resets on restart.
Use `--persist` to retain data for that build and port, or `--bare` to skip the
catalogue. The cache under `$XDG_CACHE_HOME/arc-console` (default
`~/.cache/arc-console`) contains builds and any persistent databases.

The server uses selected Worker handlers, PGlite and synthetic provider
records. Writes stay local.
The local Chatwoot adapter models the API inbox, contact and conversation
last-seen timestamp in a separate Postgres schema. It never calls the network.
Open Support in two browser profiles using the same server and team. Open
Connecting my laptop in one. The unread dot clears in the other on refresh
or within the 15-second foreground poll. Mark as unread to restore it.
The reminder belongs to the viewer and leaves Chatwoot's timestamp intact.

Visit `/review-mode?member` or `/review-mode?team` to switch accounts.
The role cookie is for local testing only. Keep the server private.
The frozen ClawHub catalogue in `e2e/fixtures/catalog.json` contains list,
detail and icon responses from the local preview cache, keyed by request path.
It does not track live catalogue changes.

The combined console uses this frozen catalogue for templates, so creating an
agent is repeatable. Its plugin and skill search, plugin details and tool icons
come live from the public ClawHub API and need internet access. Search text goes
to ClawHub. Cookies, credentials and account data do not. Without internet, only
those views show an error. The Support, Agents and Billing labs, `--check` and
`--bare` do not contact ClawHub.

## How sign-in works

```
browser ──► Cloudflare Access ──► Platform console Worker (worker/)
               │  (Keycloak is the sign-in provider)
               └─ one Access session also opens each claw
```

1. Cloudflare Access sits in front of the console and every claw.
2. Access signs the person in with Keycloak. The Access session is shared, so
   the person signs in once.
3. The Worker checks the `Cf-Access-Jwt-Assertion` token (issuer, audience,
   RS256 key from `<team>/cdn-cgi/access/certs`) on every `/api/*` call.
4. The Worker reads the claw list from KV and returns only the claws that
   match the person's email or email domain.

With `CONSOLE_SIGNIN=on` (platform#1927), the console Access app covers only
`/api/staff/*`. Every other path takes the Worker's own Keycloak sign-in
(`worker/signin.ts`: client `console-signin`, PKCE, a sealed cookie, and a
Keycloak refresh every 5 minutes), so a person who uses only the console
takes no Zero Trust seat. Boxes keep their Access apps.

The Worker never trusts a header without checking the token.

## Layout

| Path               | What it holds                                                                  |
| ------------------ | ------------------------------------------------------------------------------ |
| `src/`             | React app (shadcn/ui, TanStack Router, Tailwind 4)                             |
| `worker/`          | Cloudflare Worker: Access check, `/api/me`, `/api/me/claws`                    |
| `theme/`           | Keycloak sign-in theme for accounts.arcforge.au (see `theme/README.md`)        |
| `e2e/`             | Sign-in test on a real Keycloak, CI lane `checks-ui-sign-in` (`e2e/README.md`) |
| `docs/features.md` | Feature checklist: each feature, its page, data route and owner test           |
| `wrangler.jsonc`   | Worker config for local runs (deploy config lives in the platform repo)        |

## Run it

```sh
pnpm install
node scripts/stage.mjs   # Local sample UI on port 5173, ignores .env files
pnpm dev                 # UI only, needs VITE_DEMO=1 for sample data
VITE_DEMO=1 pnpm dev     # UI with synthetic data (no sign-in)
pnpm build && pnpm dev:worker   # Worker + built UI on wrangler dev
```

Checks:

```sh
pnpm lint && pnpm format:check
pnpm test:worker
pnpm test:browser:install && pnpm test:ui
pnpm build && pnpm build:worker
pnpm test:sign-in        # needs Keycloak, see e2e/README.md
```

## Demo preview lifetime

The page query client owns demo data until reload. In demo mode, cached
fixtures do not refetch or expire after navigation. Reload creates a new
client and restores the fixtures. Production freshness and expiry are unchanged.
Run `pnpm test:demo-state` for unseeded browser proof across the normal
ten-second freshness boundary. This check is separate from release sign-in.

## Deploy contract

The stack [`tofu/console`](../tofu/console/README.md) deploys a reviewed
build of this folder. It owns the Access app, the KV namespace and all
secrets. This folder holds no secrets and no customer data.

| Item          | Value                                                                                                                                                                                                                                                                                                                      |
| ------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Build command | `pnpm install --frozen-lockfile && pnpm build && pnpm build:worker`                                                                                                                                                                                                                                                        |
| Static assets | `./dist`                                                                                                                                                                                                                                                                                                                   |
| Worker bundle | `dist-worker/index.js`                                                                                                                                                                                                                                                                                                     |
| Worker name   | `arcforge-console`                                                                                                                                                                                                                                                                                                         |
| KV binding    | `CLAWS`, key `claws`: JSON array of claw records                                                                                                                                                                                                                                                                           |
| Vars          | `ACCESS_TEAM_DOMAIN`, `ACCESS_AUD`, `ACCOUNTS_URL` (optional)                                                                                                                                                                                                                                                              |
| Error reports | Optional var `SENTRY_DSN` (`worker/errors.ts`). The page sends errors to `POST /api/errors` (signed in, own origin); the Worker keeps error events only, removes user, headers, cookies, query strings, bodies and email addresses, then forwards to Sentry. Without it nothing leaves the Worker. Needs `CONSOLE_ORIGIN`. |
| Accounts      | All or none (`worker/keycloak.ts`): vars `KEYCLOAK_ADMIN_ORIGIN`, `KEYCLOAK_ISSUER`, `KEYCLOAK_CLIENT_ID`, `CONSOLE_ORIGIN`; secrets `KEYCLOAK_CLIENT_SECRET`, `KEYCLOAK_ACCESS_CLIENT_ID`, `KEYCLOAK_ACCESS_CLIENT_SECRET`. Without them the account routes answer 404.                                                   |
| Routing       | Every path runs the Worker first: `/api/*` answers JSON, public checkout endpoints handle test purchases; remaining paths serve assets with SPA fallback, and all get the security headers (CSP, no framing, no referrer)                                                                                                  |

Bundle: `scripts/console/check-bundle.sh --write` (from the repository root)
writes the build into `tofu/console/bundle/`; commit it with the `ui/` change.
CI rebuilds and compares it. The deploy host never runs pnpm. The Keycloak
sign-in theme JAR still comes from release v0.3.0 of the old
`arcforgelabs/console` repo until a new theme version is needed.

Claw record:

```json
{
  "name": "acme-main",
  "label": "Acme main claw",
  "hostname": "acme.claw.arcforge.au",
  "emails": ["jordan@acme.example"],
  "email_domains": ["acme.example"],
  "status": "running",
  "version": "2026.10.1"
}
```

## Test checkout (inactive by default)

Public `/buy` and `/buy/status` use `/checkout/*` and `/webhooks/stripe`,
not `/api/*`. All existing API authentication is unchanged. The server catalogue
is empty by default; no provider resources or real prices are configured.
See [test checkout contract and activation gates](docs/checkout-test-mode.md).

## Plan

Next pages: team seats,
usage, app care plans, support tickets, billing (Stripe customer portal).

## Licence

MIT. Started from [shadcn-admin](https://github.com/satnaing/shadcn-admin)
(MIT, Sat Naing). See `LICENSE`.

Authenticated claw purchases reserve a durable order before creating payment,
then embed Stripe at /purchase/:order; /create-agent uses the buyer's owned
accounts rather than public /buy. Worker-first production document routing
carries the same Stripe CSP across reloads and SPA transitions. Migration 0008,
a matching-account publishable key and sandbox acceptance are required before
activation; defaults stay closed. Recovery and proof boundaries:
[authenticated checkout](docs/checkout-test-mode.md#authenticated-embedded-claw-purchase-1280).

## Public legal documents

The console links to arcforge.au. The [legal export](https://github.com/arcforgelabs/business/tree/master/legal/public)
writes ui/legal-release.json. Platform Deploy reads this file from the reviewed workflow checkout on main.
It checks all six live pages when preparing the release and again before recording approval.
Publish the matching website first. Missing files, unavailable pages and changed wording stop the release.
The console build needs no website access. This check does not record customer acceptance.
