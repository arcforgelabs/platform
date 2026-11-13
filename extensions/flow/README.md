# Flow for OpenClaw

Unofficial accounts dashboard for OpenClaw, maintained by Arc Forge Labs and
inspired by [Flow](https://github.com/arcforgelabs/flow). The owner sees money
owed, money overdue and invoices by status on a native **Accounts** page and
side panel, and asks the agent to do the work.

Status: stage 1. Flow keeps its own book of record, has a no-model Xero sync
script (`automations/xero-sync.js`), fixed money rules, approval gates and
native screens over the book of record.

## Storage

Flow follows the storage pattern of OpenClaw's Knowledge plugin, written against
plain `node:sqlite` so it uses no private plugin SDK subpath.

| Path in the Gateway state folder | Holds |
| --- | --- |
| `flow/registry.sqlite` | Each connected organisation and its books file |
| `flow/books/<org id>.sqlite` | One organisation's book of record: work items, source receipts, source inbox, append-only history, request receipts |

- All books work runs in one worker thread per organisation (`src/storage/worker.ts`).
- Each schema change is a numbered step that only adds. A file from a newer Flow, or a file that is not a Flow database, is refused and left unchanged.
- Every record has a hidden UUID v7 ID that never changes. Display numbers are optional and may repeat; repeats are reported.
- `sourceCheck` answers missing, unchanged or changed for a source record (provider, key, SHA-256). An unchanged record costs no write. A changed record never overwrites Flow's copy: it goes to the source inbox for a rule or a person.
- Batches are all or nothing, and a replayed request ID returns its first receipt.
- `backupResources` includes the `flow` folder, so OpenClaw backups take verified SQLite snapshots.

## Fixed money rules

Ledgers need the same answer every time, so Flow's rules are data checked by
pure functions (`src/rules/engine.ts`), in live Flow's When, If, Then shape.
No model takes part.

- **When**: `item_ready` (ready for its next step) or `source_changed` (the other system changed a record Flow holds).
- **If**: every condition matches a field (kind, state, amount, currency, age_days, display_ref, source), a test and a value.
- **Then**: `hold` (a person decides), `skip` (automations never act), `flag` (goes on, with a note), `no_charge` (kept, never billed).
- A matching `no_charge` wins over every `hold` and over `skip` rules below it; `skip` wins over `hold`.
- A new book starts with three starter rules. Rules are never deleted (turn one off), every save is kept in an append-only rule history, and a change needs the revision the caller read.
- The engine has no timer, queue or approvals. An OpenClaw automation or a tool asks it (`flow_decide`, `flow_get_change`).

### Gates

`flow_apply_change` copies a change from Xero onto Flow's record, and `flow_dismiss_change` keeps Flow's copy. Before an agent or a script calls either one, Flow's `before_tool_call` hook asks the rules (`src/rules/gate.ts`):

- `hold`: OpenClaw's plugin approval asks the person (allow once or deny), bound to the signed-in operator. With no approval screen connected, the call is blocked.
- `skip`: the call is blocked. Only a person in Flow can settle it.
- The operation checks again on its own. An agent or a script may settle a held change only with a one-time grant that the approval left in memory for that exact decision (apply or keep), entry and hash, so a path that skips the hook is refused.
- Rules decide what needs a person, so every rule change from an agent (`flow_save_rule`) asks the person too. The prompt shows the whole rule after and before the change, and the grant covers only those exact bytes.
- Changes for one record settle newest first. Settling the newest closes the older ones (history says which one replaced them), so an older version never overwrites a newer one.
- `source_changed` rules test the record as it would be after the change.

Limits:

- A person is a Gateway client with operator write access that uses Flow's screens. The Gateway gives no stronger proof that a human is there. An agent with a shell on the Gateway host is outside what any plugin gate can stop: keep such tools off agents that work on the books.
- The sync script and an agent both write through `flow_write_work_items`, and OpenClaw does not tell them apart. An agent could put made-up Xero values in the inbox, and a made-up newer version holds back the real one until a person settles it. The person sees them in **Changes** before anything is applied; a later step reads Xero again before a change is shown.

Lobster's SDK resume token is plain base64 JSON with the items inside and no signature. Flow never trusts items carried in a token: it re-reads the book and binds each approval to the exact inbox entry and hash.

## What it adds

| Surface | Name | What it does |
| --- | --- | --- |
| Page, sidebar entry and side panel | Accounts | Tabs: **Overview** (needs a person, counts by kind), **Work** (newest items, by kind), **Changes** (Apply or Keep each change from Xero), **Rules** (turn each rule on or off) |
| Agent tools | `flow_*` | Organisations, work items, source checks and inbox, changes, rules and decisions; see `openclaw.plugin.json` |

A person's tap on the page is the approval: the gate asks only agents and
scripts. Every write sends a `changed` event, so open screens refresh. People
and access come from the Gateway sign-in; Flow keeps no user list of its own.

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

## Design record

Pages, screenshots and decisions: [`docs/design/`](docs/design/README.md).
