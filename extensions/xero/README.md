# Xero for OpenClaw

Unofficial OpenClaw integration maintained by Arc Forge Labs; not affiliated
with or endorsed by Xero Limited.

This package bundles the reusable Xero connector and a thin native OpenClaw
adapter. It supports cashflow, profit and loss, aged receivables/payables,
tenant checks, and dry-run finance workflows. Writes require an explicit
preflight/audit report and operator confirmation.

## OAuth setup

Each customer uses their own Xero app. Arc Forge does not ship or run a shared
Xero app, and no Arc Forge service takes part in the login.

1. Sign in at [developer.xero.com](https://developer.xero.com/app/manage) and
   create an app of type **Auth code with PKCE** (no client secret).
2. Add the redirect URI that `xero auth app-config` prints (for example
   `http://localhost:8765/callback`, or the Gateway `/xero/oauth/callback`
   route when the box serves it).
3. Give the client ID to the connector. The client ID is not a secret.

```sh
xero auth configure-app --client-id <your-app-client-id>
# On a Gateway server, also pass:
#   --redirect-uri https://<gateway-public-origin>/xero/oauth/callback
xero auth app-config --strict
xero auth login --print-url
xero tenants list --refresh
xero tenants use <tenant-id>
xero smoke organisation
```

`configure-app` writes `~/.config/arc-forge-tools/xero/oauth-app.json` with mode
`0600`. `ARC_FORGE_XERO_CLIENT_ID` and `ARC_FORGE_XERO_REDIRECT_URI` override it.

PKCE verifiers and Xero tokens stay on the installation, in the connector's
local protected store. Only a successful token exchange plus an organisation
API check proves the connection. Do not put tokens, tenant IDs or populated
profile packs in this package.

## One connection, one organisation

Each installation holds one Xero connection and acts only on its pinned
organisation. A login keeps an existing pin that is still authorised, and
pins the organisation itself only when the grant covers exactly one. Otherwise
nothing is pinned and every API call refuses until an operator runs
`xero tenants use <tenant-id>`. Nothing falls back to another
organisation, and agent tools take no tenant argument. A leftover registry from
the retired multi-business layout makes every command refuse until it is
removed.

## Shared MCP server (0.4+)

The `xero` MCP server is one shared streamable-HTTP server at
`http://127.0.0.1:8796/mcp`. It is not a stdio process per agent session.
Every session on the Gateway shares one backend chain: the official Xero Node
server and the workflows companion. Stdio MCP runtimes are
session-scoped in OpenClaw and stay alive until the session is reset, so the
old per-session chain grew with the number of sessions.

The plugin owns the server. At Gateway start a background service probes
`/healthz`. If nothing healthy answers, it starts one server, restarts it if
it crashes, and stops it with the Gateway. Because the plugin starts it, the
server always runs the current plugin version after `openclaw plugins update`
and a Gateway restart. If an operator already runs the systemd unit
(`xero-mcp service install`), the plugin stands down. Set
`plugins.entries.arcforgelabs-xero.config.sharedServiceAutoStart` to `false`
to require an external server.

The server starts its backend chain as soon as it starts. New sessions do
not wait for it: `initialize` answers at once and `tools/list` comes from the
tool catalogue cached on disk, refreshed whenever a backend comes up with a
changed list. Only the first start after an install or upgrade, with no cache
yet, holds `tools/list`, for at most 8 seconds.

Timeouts: `connectionTimeoutMs` is 5 s, so a wedged server costs a new session
at most 5 s. `requestTimeoutMs` stays 130 s because OpenClaw 9.8 applies it to
tool calls too, and a call can queue for up to 120 s on the account-wide
operation lock. OpenClaw also uses it as the tool-listing timeout, but listing
answers from the cache.

The server binds loopback only and checks `Host`/`Origin`. Tokens never
reach it through the environment; they stay in the encrypted local store.

```sh
openclaw mcp status --verbose          # xero: streamable-http, 127.0.0.1:8796
xero-mcp health                        # exit 0 when every backend is up
```

`xero_status` reports the same health under `sharedService`. As a safety net
for any remaining stdio MCP servers, set `mcp.sessionIdleTtlMs` (for example
`600000`, 10 minutes). Apply plugin installs and updates with a Gateway restart.

## Tool policy

`xero_status` is read-only and joins the `coding`, `messaging` and `full`
profiles. `xero_changes`, `xero_evidence_attachments` and `xero_evidence_audit` are read-only,
return their results inline, and join the `coding` and `full` profiles. A host
with a restrictive
`tools.allow` list grants the plugin by id rather than listing every tool:

```sh
openclaw config set tools.alsoAllow --strict-json '["arcforgelabs-xero"]'
```

Merge `arcforgelabs-xero` into an existing `alsoAllow` array; do not replace
unrelated entries. `tools.sandbox.tools` is a separate gate. The Xero API tools
come from the `xero` MCP server and follow the normal MCP tool policy. Verify
with `xero_status` in a fresh session.

## OpenClaw surfaces

- Native MCP server: `xero` (shared streamable HTTP, loopback)
- Read-only local tool: `xero_status`
- Read-only change feed: `xero_changes` (one page of invoices, bills,
  payments, contacts, credit notes or bank transactions changed since a time,
  read with If-Modified-Since, oldest change first, each record with a SHA-256
  so a sync client such as Flow skips records it already holds)
- Read-only Xero tools: `xero_evidence_attachments` (list, or download a
  bill's original upload as base64) and `xero_evidence_audit` (bills or
  invoices with no source document)
- Read-only Gateway bindings: `xero.status`, `xero.oauth.contract`,
  `xero.connection`, `xero.tenants.local`. `xero.connection` runs one local
  `auth status` call and returns one plain state: `ready`, `needs-sign-in`,
  `needs-approval`, `no-organisation`, `choose-organisation` or
  `unavailable`. `plugins.inspect` cannot report this sign-in, because the
  connector keeps its own approved-identity token store.
- CLI command: `openclaw xero ...`

## Host files

Agent tools never accept a Gateway host path. `xero_evidence_attachments`
download returns `content_base64` with `filename`, `content_type`, and
`byte_count`, up to 4 MiB; larger files fail closed. `xero_evidence_audit`
returns its report inline, with full totals and each missing-record list capped
by `max_records` (default 200, maximum 1000). Writing a file to disk is an
operator action through the CLI:

```sh
xero evidence attachments download bill <InvoiceID> <FileName> --out <path>
xero evidence audit --kinds bill --out <path>
```

The package is OpenClaw-only. It does not publish Codex, Claude, or
ClawHub catalog metadata.
