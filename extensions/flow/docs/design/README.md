# Flow plugin: design record

The pages, screenshots and decisions behind the Flow plugin, kept with the code
so they outlive the chat threads that made them. Each `*.html` page is
self-contained (open it in a browser, no network needed). Each `*.src.html` is
its source for the explainer kit; `logos.js` holds the logos the sources use.

This folder is not part of the plugin package (`package.json` `files`).

## Pages

| Page | What it shows | Published copy |
| --- | --- | --- |
| [flow-design-v6.html](flow-design-v6.html) | The plugin as built: book of record, rules, gate, screens, test proof | [Flow design v6](https://claude.ai/artifact/3GTMFTjjhUMa4Yd9ornRBW) |
| [flow-design.html](flow-design.html) | Design v5, before the build (work items, storage, door, scribes) | Earlier version of the page above |
| [flow-plugin.html](flow-plugin.html) | First plan: Flow as a native plugin, stages 0 to 6 | [Plan](https://claude.ai/artifact/HKNxoVnJmKK686SYR56wnC) |
| [feature-map.html](feature-map.html) | Which Flow features go in the core and which become connections | [Feature map](https://claude.ai/artifact/BbmsTjKfczAd6KVgydUTjq) |
| [granola.html](granola.html) | How the Knowledge plugin uses the Granola plugin, the model for Flow and Xero | [Granola breakdown](https://claude.ai/artifact/58EimJ8WmK9StzX36SJT2W) |
| [kbuild.html](kbuild.html) | How the Knowledge plugin is built (storage, schema steps, tests) | Guide page |

The architecture comparison (designs A, B and C) is published at
[Plugin architecture](https://claude.ai/artifact/6q89R5aKDgwiWvxePWFH3X).

## Screenshots

All from a throwaway local Gateway (OpenClaw 2026.11.3, loopback, no model)
with synthetic data.

| File | Shows |
| --- | --- |
| [screens/tap-overview.png](screens/tap-overview.png) | Overview tab |
| [screens/flow-desk-changes.png](screens/flow-desk-changes.png) | Changes tab, desktop |
| [screens/flow-phone-rules.png](screens/flow-phone-rules.png) | Rules tab, phone |
| [screens/changes-error-desk.png](screens/changes-error-desk.png), [screens/changes-error-phone.png](screens/changes-error-phone.png) | A failed Apply: red row, error and Copy error |
| [screens/rules-focus-desk.png](screens/rules-focus-desk.png) | A rule link from a change opens that rule |
| [screens/flowui-desk.png](screens/flowui-desk.png), [screens/flowui-phone.png](screens/flowui-phone.png) | Stage 0 skeleton page |

## Decisions (13 November 2026)

- **Architecture B:** a new accounts core with its own book of record, and one connection port. Xero first, through the Xero plugin. A hosted Flow is a later connection.
- **Own book of record,** synced with Xero. A disagreement goes to a person, never an overwrite.
- **Work items:** invoices, bills, payments, credit notes and jobs are one kind of record, each with a hidden UUID v7 and optional display numbers.
- **Storage like Knowledge:** `node:sqlite` files in the Gateway state folder, a worker per organisation, numbered schema steps that only add.
- **No model for sync and rules.** An OpenClaw automation runs the no-model Xero sync script. Rules are fixed data (When, If, Then).
- **Gates:** OpenClaw plugin approval for agents and scripts; a tap in Flow's screens is the person's approval.
- **Lobster SDK:** a pinned dependency for multi-step flows. Its resume token is unsigned, so Flow never trusts items carried in one.
- **Home:** `extensions/flow`, package `@arcforgelabs/openclaw-flow`, released to ClawHub with `plugin-clawhub-release.yml`.
- **Every error has Copy error:** the copied text is a prompt an agent can act on with Flow's tools. The failing row shows in red and names its rule, with a link.

## State and next steps

- Merged in platform#1145 after two independent review rounds. Limits are in the plugin README ("Gates").
- **Not installed anywhere.** Haven is short of disk; the install waits for the move to the new team server. It needs a Deploy record and Samuel's go, then a Xero sign-in for his organisation.
- After that: the Xero webhook path (platform PR and security review), then the first ClawHub publish (Samuel's go).
- Later: one back end for the Flow web app and this plugin, so an external UI and the plugin share the same books: [flow#539](https://github.com/arcforgelabs/flow/issues/539).
