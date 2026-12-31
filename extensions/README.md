# Extensions

Arc Forge's OpenClaw plugins, one folder each, as upstream OpenClaw keeps its
official plugins in `extensions/<name>/`. For Chatwoot, Connector, Flow, Coordinator and the Bitwarden tests, run
`python3 -BI scripts/platform-core.py materialize plugins` from the Platform
root. Each assembled folder is a self-contained npm
package with its own lockfile, tests and `openclaw.plugin.json`.

| Folder | Package | Plugin ID | What it does |
| --- | --- | --- | --- |
| [`artifact-review`](artifact-review/README.md) | `@arcforgelabs/openclaw-artifact-review` | `arcforgelabs-artifact-review` | Native isolated static HTML/SVG review; revision-bound notes and explicit chat handoff (not installed) |
| [`bitwarden`](bitwarden/README.md) | `@arcforgelabs/openclaw-bitwarden-autofill` | `arcforgelabs-bitwarden-autofill` | Sign-in fill from Bitwarden (`bitwarden_autofill`); the agent never sees the password |
| [`chatwoot`](chatwoot/README.md) | `@arcforgelabs/openclaw-chatwoot` | `arcforgelabs-chatwoot` | Live named staff replies in verified local Support Lab sessions (receive only) |
| [`connector`](connector/README.md) | `@arcforgelabs/openclaw-connector` | `arcforgelabs-connector` | The box's line to the Arc Forge console: settings line (agent picture, name, update, telemetry) and support ticket tool (`arcforge_support_ticket`, default off) |
| [`coordinator`](coordinator/README.md) | `@arcforgelabs/openclaw-coordinator` | `arcforgelabs-coordinator` | Default-off wake for one exact coordinator when a tracked worker run settles |
| [`deputy`](deputy/README.md) | `@arcforgelabs/openclaw-deputy` | `arcforgelabs-deputy` | Dormant. Deputy REST tools (`deputy_*`), permanent token |
| [`fergus`](fergus/README.md) | `@arcforgelabs/openclaw-fergus` | `arcforgelabs-fergus` | Fergus REST tools (`fergus_*`), personal access token |
| [`flow`](flow/README.md) | `@arcforgelabs/openclaw-flow` | `arcforgelabs-flow` | Accounts dashboard page, side panel and tools (`flow_*`); skeleton, no data source yet |
| [`hubspot`](hubspot/README.md) | `@arcforgelabs/openclaw-hubspot` | `arcforgelabs-hubspot` | HubSpot tools (`hs_*`) |
| [`local-browser`](local-browser/README.md) | `@arcforgelabs/openclaw-robo-local-browser` | `arcforgelabs-robo-local-browser` | Inspect, click, and type in a visible Linux desktop browser tab |
| [`maintenance`](maintenance/README.md) | `@arcforgelabs/agent-maintenance` | `agent-maintenance` | Check for plugin updates and approve them in chat |
| [`model-instructions`](model-instructions/README.md) | `@arcforgelabs/model-notes` | `model-instructions` | Local Ollama provider and model guidance |
| [`xero`](xero/README.md) | `@arcforgelabs/openclaw-xero` | `arcforgelabs-xero` | Xero MCP and CLI; each customer uses their own Xero app |

Moved from `arcforgelabs/tools` `extensions/` at 61337db on 11 November 2026
(Samuel's card: plugins live in `platform/extensions/<name>`; the
`arcforgelabs/marketplace` repo closes). Xero followed with its connector in
`xero/connector/`. The shared Arc Forge Xero app and its `connect.arcforge.au`
sign-in step did not move: each customer uses their own Xero app.

## Check a plugin

Field is retired. Before restoring Deputy, refresh its dependencies and restore its build, staging checks and release eligibility.

The `checks-extensions` CI lane checks active plugins and reuses matching Core results. OpenClaw
needs Node 24 or newer.

```bash
cd extensions/<name>
npm ci
npm test
npm run build --if-present
```

`xero` also runs its Python connector tests (`connector/tests/test_*.py`,
needs the `cryptography` package). `lib/` and Artifact Review’s `dist/` are
build output and are not committed.

## Release

ClawHub is the only public channel. Package names, plugin IDs and skill names
stay as published, so installed Gateways keep updating.

Use [Plugin ClawHub Release](../.github/workflows/plugin-clawhub-release.yml)
on main. Keep **dry_run=true** for validation (the default).

1. The test job installs, tests and builds without release secrets.
2. The test job transfers `lib/`, or only `dist/` and the generated root
   manifest for Artifact Review, with a source commit marker. Artifact Review’s
   Python stage checks its build receipt against source and output hashes.
3. The pack job stages the payload with the leak-guard key in its existing
   stage step only. It runs no npm build or plugin code with the key.
   It packs once and saves the tarball and approval receipt.
4. The pinned official reusable workflow always validates with dry_run=true.
5. Fergus, HubSpot, Artifact Review, Maintenance, Model Notes, Xero, and Linux Desktop Browser use the official pinned
   CLI and the protected `clawhub-release` environment.

For a real release, set dry_run=false. Before approving the environment job,
Samuel must approve the exact package name, version, source commit, run ID,
attempt, artifact name and tarball SHA-256 in the pack summary and
`clawpack-<plugin>/approval.json`. A previous dry-run's bytes are not this run's
approval. A rerun has a new attempt and needs fresh preparation and approval;
do not rerun only the publish job. No package is rebuilt after approval.
The final job verifies the same tarball and metadata and saves
`clawhub-publication-<plugin>`. A successful upload means ClawHub accepted
delivery. Publication and scans can still be pending. Check the
[delivery summary and later status](../scripts/plugin-release/README.md#delivery-and-publication)
before installing or retrying. Never resubmit a pending version.

### Setup blockers (not performed by a source merge)

The [manual setup](../docs/operations/clawhub-release.md) configures the shared
environment. The reviewed [GitHub stack](../tofu/github/clawhub-release.tf)
records the same rules: main branch only, Samuel as sole reviewer, no admin
bypass. Samuel may approve a run he dispatched. Auto-creation is not protection.
The workflow reads the live rules before entering the environment and again
after approval. Missing rules or denied metadata reads stop the release.

The environment must hold CLAWHUB_RELEASE_TOKEN. Never use a repository
secret, leak-guard, artifacts or outputs to relay it. No token value belongs
in source or OpenTofu state. Manual placement uses GitHub’s environment UI,
not the admin gateway.
This source patch places no credential and changes no live protection.

The Barnacle App and its installation must permit reads of environment
protection, branch
policies and environment-secret metadata. That permission is not established
by this patch. A 403/404 is a release blocker, not a reason to skip preflight
or widen credentials. Resolve the read route through its reviewed owner first.
The token reaches only the final upload step. The CLI is installed before
that step; a private mode-0600 config is removed on exit. The upload accepts
the approved .tgz as data; it does not install or execute plugin code.

The pinned oven-sh/setup-bun action must also be admitted by the repository
and organization Actions policies. Those selected-action reads were refused
by the current read route; no allowlist was changed. Treat tooling admission
as unverified until its owner supplies a read receipt.
