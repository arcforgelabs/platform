# Extensions

Arc Forge's OpenClaw plugins, one folder each, as upstream OpenClaw keeps its
official plugins in `extensions/<name>/`. Each folder is a self-contained npm
package with its own lockfile, tests and `openclaw.plugin.json`.

| Folder | Package | Plugin ID | What it does |
| --- | --- | --- | --- |
| [`bitwarden`](bitwarden/README.md) | `@arcforgelabs/openclaw-bitwarden-autofill` | `arcforgelabs-bitwarden-autofill` | Sign-in fill from Bitwarden (`bitwarden_autofill`); the agent never sees the password |
| [`connector`](connector/README.md) | `@arcforgelabs/openclaw-connector` | `arcforgelabs-connector` | The box's line to the Arc Forge console: settings line (agent picture, name, update, telemetry) and support ticket tool (`arcforge_support_ticket`, default off) |
| [`coordinator`](coordinator/README.md) | `@arcforgelabs/openclaw-coordinator` | `arcforgelabs-coordinator` | Default-off wake for one exact coordinator when a tracked worker run settles |
| [`deputy`](deputy/README.md) | `@arcforgelabs/openclaw-deputy` | `arcforgelabs-deputy` | Deputy REST tools (`deputy_*`), permanent token |
| [`fergus`](fergus/README.md) | `@arcforgelabs/openclaw-fergus` | `arcforgelabs-fergus` | Fergus REST tools (`fergus_*`), personal access token |
| [`flow`](flow/README.md) | `@arcforgelabs/openclaw-flow` | `arcforgelabs-flow` | Accounts dashboard page, side panel and tools (`flow_*`); skeleton, no data source yet |
| [`field`](field/README.md) | `@arcforgelabs/openclaw-field` | `arcforgelabs-field` | Field MCP connector, OAuth |
| [`hubspot`](hubspot/README.md) | `@arcforgelabs/openclaw-hubspot` | `arcforgelabs-hubspot` | HubSpot tools (`hs_*`) |
| [`xero`](xero/README.md) | `@arcforgelabs/openclaw-xero` | `arcforgelabs-xero` | Xero MCP and CLI; each customer uses their own Xero app |

Moved from `arcforgelabs/tools` `extensions/` at 61337db on 11 November 2026
(Samuel's card: plugins live in `platform/extensions/<name>`; the
`arcforgelabs/marketplace` repo closes). Xero followed with its connector in
`xero/connector/`. The shared Arc Forge Xero app and its `connect.arcforge.au`
sign-in step did not move: each customer uses their own Xero app.

## Check a plugin

The `checks-extensions` CI lane runs these steps for every folder. OpenClaw
needs Node 24 or newer.

```bash
cd extensions/<name>
npm ci
npm test
npm run build --if-present
```

`xero` also runs its Python connector tests (`connector/tests/test_*.py`,
needs the `cryptography` package). `lib/` is build output and is not committed.

## Release

ClawHub is the only public channel. Package names, plugin IDs and skill names
stay as published, so installed Gateways keep updating.

[`plugin-clawhub-release.yml`](../.github/workflows/plugin-clawhub-release.yml)
publishes one plugin. It has upstream's workflow name, and it calls ClawHub's
official reusable workflow for plugin monorepos (`openclaw/clawhub`
`package-publish.yml`, pinned by commit).

1. `pack`: `npm ci`, `npm test`, `npm run build --if-present`, then
   `scripts/stage-release.py` (payload, leak and symlink checks; the leak
   check reads the keyed-hash deny list of
   [`scripts/public-guard`](../scripts/public-guard/README.md) and refuses
   without its key), then
   `clawhub package pack` makes the ClawPack.
2. `publish`: ClawHub validates and publishes the ClawPack with
   `source_path: extensions/<name>`.

Run it from Actions with `dry_run` on (the default) first. A real publish is a
release: it needs Samuel's go each time.

Auth is GitHub OIDC through ClawHub trusted publishing, so no token is stored.
Before the first real publish from this repo, a ClawHub maintainer of the
`arcforgelabs` publisher sets it once per package:

```bash
clawhub package trusted-publisher set @arcforgelabs/openclaw-<name> \
  --repository arcforgelabs/platform \
  --workflow-filename plugin-clawhub-release.yml
```
