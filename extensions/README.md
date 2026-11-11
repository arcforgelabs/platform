# Extensions

Arc Forge's OpenClaw plugins, one folder each, as upstream OpenClaw keeps its
official plugins in `extensions/<name>/`. Each folder is a self-contained npm
package with its own lockfile, tests and `openclaw.plugin.json`.

| Folder | Package | Plugin ID | What it does |
| --- | --- | --- | --- |
| [`deputy`](deputy/README.md) | `@arcforgelabs/openclaw-deputy` | `arcforgelabs-deputy` | Deputy REST tools (`deputy_*`), permanent token |
| [`fergus`](fergus/README.md) | `@arcforgelabs/openclaw-fergus` | `arcforgelabs-fergus` | Fergus REST tools (`fergus_*`), personal access token |
| [`field`](field/README.md) | `@arcforgelabs/openclaw-field` | `arcforgelabs-field` | Field MCP connector, OAuth |
| [`hubspot`](hubspot/README.md) | `@arcforgelabs/openclaw-hubspot` | `arcforgelabs-hubspot` | HubSpot tools (`hs_*`) |

Moved from `arcforgelabs/tools` `extensions/` at 61337db on 11 November 2026
(Samuel's card: plugins live in `platform/extensions/<name>`; the
`arcforgelabs/marketplace` repo closes). Xero moves in a separate pull request
with its connector and its `connect.arcforge.au` sign-in service.

## Check a plugin

The `checks-extensions` CI lane runs these steps for every folder. OpenClaw
needs Node 24 or newer.

```bash
cd extensions/<name>
npm ci
npm test
npm run build
```

`lib/` is build output and is not committed.

## Release

ClawHub is the only public channel. Package names, plugin IDs and skill names
stay as published, so installed Gateways keep updating. The release workflow,
in the shape of upstream's `plugin-clawhub-release.yml`, comes in a later pull
request; until then `scripts/stage-release.py` in each folder stages a payload
and does not publish it.
