# Flow for OpenClaw

Unofficial accounts dashboard for OpenClaw, maintained by Arc Forge Labs and
inspired by [Flow](https://github.com/arcforgelabs/flow). The owner sees money
owed, money overdue and invoices by status on a native **Accounts** page and
side panel, and asks the agent to do the work.

Status: stage 0 skeleton. The screens, the operations and the agent tools work,
but no data source is set up yet, so every count is zero. The data source waits
on the architecture choice (own store, hosted Flow, or a port of Flow's engines).

## What it adds

| Surface | Name | What it does |
| --- | --- | --- |
| Page and sidebar entry | Accounts | Money owed and overdue, and counts for Draft, Awaiting payment, Overdue, Paid and Void |
| Side panel | Accounts | The same view beside a chat, for phones |
| Agent tool | `flow_summary` | Reads the same summary as the page |
| Agent tool | `flow_list_invoices` | Lists invoices in one view, overdue oldest first |

Both operations are queries, so they need the `operator.read` scope. People and
access come from the Gateway sign-in. Flow keeps no user list of its own.

## Build and check

OpenClaw 2026.11.3 or newer and Node 24.

```bash
npm ci
npm test
npm run build
npm run validate
```

`npm run build` compiles `src/` to `dist/`, bundles the browser entry and writes
the `controlUi` entry into `openclaw.plugin.json`.

## Try it on a test Gateway

```bash
openclaw plugins install . --link
```

On OpenClaw 2026.11.3 native plugin screens are off by default. Turn them on
with `openclaw config set gateway.controlUi.experimental.customPlugins true`,
then reload the Control UI. Later releases turn them on by default.

Install only on a test Gateway until the plugin has a release.
