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

The Worker never trusts a header without checking the token.

## Layout

| Path               | What it holds                                                              |
| ------------------ | -------------------------------------------------------------------------- |
| `src/`             | React app (shadcn/ui, TanStack Router, Tailwind 4)                         |
| `worker/`          | Cloudflare Worker: Access check, `/api/me`, `/api/me/claws`                |
| `theme/`           | Keycloak sign-in theme for accounts.arcforge.au (see `theme/README.md`)    |
| `e2e/`             | Sign-in test on a real Keycloak, run before each release (`e2e/README.md`) |
| `docs/features.md` | Feature checklist: each feature, its page, data route and owner test       |
| `wrangler.jsonc`   | Worker config for local runs (deploy config lives in the platform repo)    |

## Run it

```sh
pnpm install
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
pnpm test:sign-in        # release tier; needs Keycloak, see e2e/README.md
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

| Item          | Value                                                                                                                                                                                                                     |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Build command | `pnpm install --frozen-lockfile && pnpm build && pnpm build:worker`                                                                                                                                                       |
| Static assets | `./dist`                                                                                                                                                                                                                  |
| Worker bundle | `dist-worker/index.js`                                                                                                                                                                                                    |
| Worker name   | `arcforge-console`                                                                                                                                                                                                        |
| KV binding    | `CLAWS`, key `claws`: JSON array of claw records                                                                                                                                                                          |
| Vars          | `ACCESS_TEAM_DOMAIN`, `ACCESS_AUD`, `ACCOUNTS_URL` (optional)                                                                                                                                                             |
| Routing       | Every path runs the Worker first: `/api/*` answers JSON, public checkout endpoints handle test purchases; remaining paths serve assets with SPA fallback, and all get the security headers (CSP, no framing, no referrer) |

Release (until the follow-up moves it here): the archived
`arcforgelabs/console` repo built each tagged commit on a GitHub-hosted
runner and attached `arcforge-console-vX.Y.Z.tar.gz` (holds
`dist/` and `dist-worker/`) and its `.sha256` file to the GitHub release.
It also attaches `arcforge-keycloak-theme-vX.Y.Z.jar` (the sign-in theme)
and its `.sha256` file. `tofu/console/bundle/RELEASE` and the Keycloak roles
pin the tag and the hashes. The deploy host never runs pnpm.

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

Design and research: arcforgelabs/platform#172. Next pages: team seats,
usage, app care plans, support tickets, billing (Stripe customer portal).

## Licence

MIT. Started from [shadcn-admin](https://github.com/satnaing/shadcn-admin)
(MIT, Sat Naing). See `LICENSE`.
