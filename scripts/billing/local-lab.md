# Local prepaid billing loop

From the repo root, use Node 24.2+ with the locked UI dependencies installed
(`cd ui` and `pnpm install --frozen-lockfile`). Use Python 3.11+ on Linux or
in the default WSL distro on Windows. Use a disposable checkout with no secrets.
The Windows launcher runs Python in WSL from the checkout directory.

```sh
node ui/e2e/fixtures/billing-lab.mjs
```

Each run uses a new SQLite wallet, a local Miniflare SQLite Durable Object
and the Console's in-memory Postgres fixture. It exercises the funding route,
payment and ownership checks, a pinned synthetic USD/AUD rate, a request race,
changed request and reservation IDs, a lost response, daily close, delivery
replay and grant readback. No keys, cloud account, local model or billable
inference are needed. The fixture supplies the authority and operation digest,
the provider response, daily report, delivery acknowledgement and updated grant.
The race tests the isolated fence module, not the published ClawRouter bundle.
A second independent request simulates a lost reply and remains consumed.

For a browser check, keep the normal Console preview on 127.0.0.1 port 32883
running with synthetic data. Start the read-only companion from the repo root.

```sh
node ui/e2e/fixtures/preview.cjs --billing-lab
```

Open http://127.0.0.1:32887/create-agent?account=c7k2mq and enter a fictional
name. Select **Create** to see the review step. It should show A$49.94.
The fixture reuses only public assets from port 32883. It rejects writes and
keeps the final funding snapshot only in memory. Other screens still use the
normal fictional datasets. Stop the companion with Ctrl+C.

The console starts with A$50.00. Reserving A$0.12 leaves A$49.88. A verified
lower ceiling frees A$0.03. The fixture's US$0.04 daily total at 1.5 leaves
A$49.94 before and after the event is reflected. An HTTP success alone cannot
clear outstanding usage.

## Deployment boundary

The fence is inactive. Production needs an authenticated wallet claim bound
to the immutable outbound request bytes and the dedicated tenant. Scope one
durable ledger to that tenant across all attempts, revisions and rotations.
Read the current unfrozen revision and policy in the same transaction. Keep
the SQL rows across restarts. The transport must send only the verified bytes
to the fixed provider with retries, redirects and alternate providers disabled.
Treat any lost acknowledgement as pending. No production entry point may
accept the fixture clock, callback, account mapping or simulated receipts.
