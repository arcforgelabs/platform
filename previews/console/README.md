# Arc Forge console preview

This branch preserves the interactive design and its UI baseline for review. It is a development preview. Keep the local server, sample data, demo invoices and Vite source transformations out of production bundles.

## Rebuild

Use a full platform checkout with Git history, Node 26, the dependencies installed for ui, and a matching OpenClaw checkout with its dependencies installed. The preview was built with OpenClaw source ba32dcf00fb71074f3e8bac94d14c1cb009430a0 and the OpenClaw 2026.12.3 CLI. Set OPENCLAW_SOURCE to that source directory and ARCFORGE_PREVIEW_OPENCLAW to the installed openclaw.mjs. Optional connector tests use ARCFORGE_PREVIEW_CONNECTOR pointing at the built connector lib/sync.js.

From the platform root run

    node previews/console/build-plan-draft.cjs
    node previews/console/agent-setup-preview.cjs previews/console/plan-draft-dist 31875

Open http://127.0.0.1:31875/create-agent and choose Default agent. Review the dedicated gateway price, switch to an existing gateway and confirm that the order shows the selected host. Local orders use a disposable SQLite database. No production credentials are needed for this flow.

See the [notification audit and connection checks](notification-audit.md) for preview behaviour and production dependencies.

## Release preparation

- Port the preview components into normal console routes and review the UI baseline separately. Retain existing checkout and provisioning safeguards.
- Replace sample gateway inventory and illustrative daily rates with authorised inventory and a server quote. Recheck capacity, membership and permissions at submission. Provision a new gateway by default. For reuse, add only the scoped agent and protect existing gateway configuration.
- Complete organisation invoicing under [RFC #2380](https://github.com/arcforgelabs/platform/issues/2380). Test both gateway paths in a sandbox and verify one charge per computer.
- Review [desktop integration requirements](systems-desktop-contract.md). Connect real data and server-side access checks for People, Systems, support and settings before enabling those surfaces.
- Run route, mobile, accessibility and end-to-end tests, obtain independent review and CI, then prepare a reviewed release through the normal deployment process.
