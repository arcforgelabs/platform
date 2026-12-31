# Extensions

Arc Forge's OpenClaw plugins, one folder each, as upstream OpenClaw keeps its
official plugins in `extensions/<name>/`. For Chatwoot, Connector, Flow, Coordinator, Deputy and the Bitwarden development tools, run
`python3 -BI scripts/platform-core.py materialize plugins` from the Platform
root. Each assembled folder is a self-contained npm
package with its own lockfile, tests and `openclaw.plugin.json`.

| Folder | Package | Plugin ID | What it does |
| --- | --- | --- | --- |
| [`bitwarden`](bitwarden/README.md) | `@arcforgelabs/openclaw-bitwarden-autofill` | `arcforgelabs-bitwarden-autofill` | Sign-in fill from Bitwarden (`bitwarden_autofill`); the agent never sees the password |
| [`chatwoot`](chatwoot/README.md) | `@arcforgelabs/openclaw-chatwoot` | `arcforgelabs-chatwoot` | Live named staff replies in verified local Support Lab sessions (receive only) |
| [`connector`](connector/README.md) | `@arcforgelabs/openclaw-connector` | `arcforgelabs-connector` | The box's line to the Arc Forge console: settings line (agent picture, name, update, telemetry) and support ticket tool (`arcforge_support_ticket`, default off) |
| [`coordinator`](coordinator/README.md) | `@arcforgelabs/openclaw-coordinator` | `arcforgelabs-coordinator` | Default-off wake for one exact coordinator when a tracked worker run settles |
| [`deputy`](deputy/README.md) | `@arcforgelabs/openclaw-deputy` | `arcforgelabs-deputy` | Dormant. Deputy REST tools (`deputy_*`), permanent token |
| [`flow`](flow/README.md) | `@arcforgelabs/openclaw-flow` | `arcforgelabs-flow` | Accounts dashboard page, side panel and tools (`flow_*`); skeleton, no data source yet |

## ClawHub plugins

Develop, test and publish the active public extensions in
[Platform Core](https://github.com/arcforgelabs/platform-core/tree/main/extensions).
Use the existing ClawHub listings for installs. Keep deployment settings and
organisation-specific policy here. Never import the release packages as source.
