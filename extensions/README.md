# Extensions

Arc Forge's OpenClaw plugins, one folder each, as upstream OpenClaw keeps its
official plugins in `extensions/<name>/`. Build and test each plugin from this checkout.
See [the shared file guide](../CONTRIBUTING.md#build-and-edit-in-platform)
before editing a plugin. Each folder is a self-contained npm
package with its own lockfile, tests and `openclaw.plugin.json`.

| Folder | Package | Plugin ID | What it does |
| --- | --- | --- | --- |
| [`bitwarden`](bitwarden/README.md) | `@arcforgelabs/openclaw-bitwarden-autofill` | `arcforgelabs-bitwarden-autofill` | Sign-in fill from Bitwarden (`bitwarden_autofill`); the agent never sees the password |
| [`chatwoot`](chatwoot/README.md) | `@arcforgelabs/openclaw-chatwoot` | `arcforgelabs-chatwoot` | Live named staff replies in verified local Support Lab sessions (receive only) |
| [`connector`](connector/README.md) | `@arcforgelabs/openclaw-connector` | `arcforgelabs-connector` | The box's line to the Arc Forge console: settings line (agent picture, name, update, telemetry) and support ticket tool (`arcforge_support_ticket`, default off) |
| [`coordinator`](coordinator/README.md) | `@arcforgelabs/openclaw-coordinator` | `arcforgelabs-coordinator` | Default-off wake for one exact coordinator when a tracked worker run settles |
| [`deputy`](deputy/README.md) | `@arcforgelabs/openclaw-deputy` | `arcforgelabs-deputy` | Dormant. Deputy REST tools (`deputy_*`), permanent token |
| [`flow`](flow/README.md) | `@arcforgelabs/openclaw-flow` | `arcforgelabs-flow` | Accounts dashboard page, side panel and tools (`flow_*`); skeleton, no data source yet |

The release tool uses a minimatch override for ignore-walk 8. On a ClawHub
upgrade, remove the override if a clean install still selects a patched
minimatch (11.0.8 or later) without it. Check with
`npm ls --prefix extensions/release minimatch` and verify each package in CI.

## Update an existing ClawHub plugin

Use the [ClawHub workflow](../.github/workflows/clawhub.yml) on Platform main.
Pull requests test the packages. A merge never publishes an update.

| Folder | ClawHub package | OpenClaw plugin ID |
| --- | --- | --- |
| fergus | @arcforgelabs/openclaw-fergus | arcforgelabs-fergus |
| hubspot | @arcforgelabs/openclaw-hubspot | arcforgelabs-hubspot |
| local-browser | @arcforgelabs/openclaw-robo-local-browser | arcforgelabs-robo-local-browser |
| maintenance | @arcforgelabs/agent-maintenance | agent-maintenance |
| model-instructions | @arcforgelabs/model-notes | model-instructions |
| xero | @arcforgelabs/openclaw-xero | arcforgelabs-xero |

1. Keep the scoped package name, publisher and plugin ID above. Change the
   version in the package, lockfile and manifests together. Use a new stable
   version higher than the listing's latest version. Keep Xero's calendar
   version in sync with both of its other plugin manifests.
2. Review the PR and the ClawHub package checks. They pack each plugin, verify
   the unpacked files against the receipt and run the ClawHub preview and
   Plugin Inspector. Use only synthetic fixtures. Never add account details,
   customer mappings, OAuth files or tokens.
3. After merge, select **Release a ClawHub plugin** on main. Leave **publish**
   off for a preview. For an update, supply release notes and select **publish**.
   Check the source commit, version and SHA-256 in the run summary before
   approving that artifact. Inspect the unpacked archive privately for customer
   data and secrets. Reject the release if that check is missing. The release job checks the same bytes, attests
   them and submits the package once. A green Actions job means the upload
   completed. Look for **Published and verified on ClawHub** on the matching
   deployment before installing. If interrupted, check the existing version
   and attempt status before retrying.

A package manager must first configure [trusted publishing](https://docs.openclaw.ai/clawhub/publishing)
for each existing listing with repository `arcforgelabs/platform`,
workflow `clawhub.yml` and environment `clawhub-release`. Protect that
environment with required reviewers and main-only deployment rules. Disable
admin bypass. Only then set the repository variable
`CLAWHUB_TRUSTED_PUBLISHING` to `enabled`. No stored publisher token is needed.
Remove that variable to pause requests. Withdraw publisher trust to revoke access.

### Existing installations

Run `openclaw plugins inspect <id> --json` first. For an existing ClawHub
install, keep the current ID and use `openclaw plugins update <id>` when
a compatible update is available. A repository move alone needs no reinstall.
For a copied archive, back up its configuration and use
`openclaw plugins install clawhub:<scoped-name>@<version> --force`
to [replace the local install](https://docs.openclaw.ai/cli/plugins/install).
Check that the ID, version, source, settings and enablement match. A managed
load path must be migrated by its operator to avoid loading the plugin twice.
