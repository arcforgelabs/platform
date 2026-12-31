# ClawRouter and Metronome on Samuel’s local workstation

Checked on 24 December 2026 at 11:26 UTC. See [the handoff](START-HERE.md) and [PowerShell helper](Test-ClawRouter.ps1). The paths and service names are specific to this workstation.

**The running lab uses the merged per-request connector.** [PR #2696](https://github.com/arcforgelabs/platform/pull/2696) merged the new per-request connector into Platform at [499b601c](https://github.com/arcforgelabs/platform/commit/499b601c43c05a6c35d8196cb70ef08a3f41a51b). The lab was upgraded separately on 24 December at 05:55 UTC. That build includes the [PR #2699](https://github.com/arcforgelabs/platform/pull/2699) upgrade fix. No charge had gone through it at inspection. All 39 stored charges came from earlier builds, so they do not prove the new connector works.

## Start here

Open PowerShell 7 in the folder containing this guide. Run either command on its own.

~~~powershell
# Inspect the existing lab. This does not start a chat.
.\Test-ClawRouter.ps1 -Mode Status

# Build and test the merged code with fake provider and billing replies.
.\Test-ClawRouter.ps1 -Mode Offline
~~~

| Question | Check | What success means |
|---|---|---|
| Is the existing lab running? | Status | Three services are active, six loopback ports appear, both routers say ready, and the billing socket exists. Compare the hashes below. |
| Does the merged code work in isolation? | Offline | All seven package checksums match. The provider tests, billing and receipt tests, and four router checks pass. The last line says “Offline checks passed.” |
| Did a real Metronome account lose exactly the right amount? | Coordinated sandbox test | Match the original transaction, customer, usage amount, draft invoice, applied credit and remaining balance. |
| How long does a customer wait for a real credit check? | Timed integration test | Measure the application, router and billing service on the same request. Separate cached checks and real refreshes. |

Status prints the service states and listening ports for inspection. It does not check whether a credential is valid or confirm that an account has funds. Offline creates a temporary checkout and database, uses cached dependencies, then removes its temporary files. It does not touch the shared billing socket, contact AWS or Metronome, or restart the preview.

## What runs where

Windows launches Ubuntu through WSL. The one shared Console preview is at [localhost:32886](http://127.0.0.1:32886). Keep that preview running. Do not start a second instance.

| Guest | Local gateway port | Account | Private router |
|---|---:|---|---|
| Scout, bbc123 | 18951 | North Shore, c7k2mq | platform-lab-router on 32919 |
| Pip, bst234 | 18953 | Studio (see lab handoff) | platform-lab-router-studio on 32920 |
| Luna and Nova, bef456 | 18952 | Separate guest | Outside this two-payer billing check |

The guest and account mapping comes from the lab handoff. The ports, router processes, health replies, billing socket and installed file hashes were checked directly. No guest sent a model request during verification.

1. The managed guest sends an Anthropic Messages request through its private tunnel to the assigned router. The lab limits output to 1,536 tokens and disables model prompt caching.
2. The router asks platform-lab-billing to reserve credit through /run/arc-billing/billing.sock. One writer owns /var/lib/arc-billing/credits.db. The router chooses the account from its trusted setup.
3. The writer can reuse a balance for up to 30 seconds. A refresh validates the contract and reads funds and the draft invoice. This balance cache is separate from model prompt caching. The lab also caps AI usage at 225,000 USD millionths per payer, or US$0.225, including prior spend and holds.
4. Once funded, ClawRouter can call the Australian Bedrock Haiku profile through Sydney. **Local chat can spend real AWS money even when Metronome uses sandbox credits.**
5. The connector uses a server-generated request ID. It matches the Worker receipt against the completed response, then queues one charge. A partial stream or uncertain outcome leaves money set aside for investigation.
6. The writer converts USD using the reservation day’s exchange rate. It sends shared_aud_usage with service ai and an integer amount in hundred-millionths of an Australian dollar. Retries reuse the transaction ID. A successful upload alone does not establish that credit was deducted.

The merged writer also checks North Shore’s daily Claw charges against the same funds. Studio has its own funding. Each lab gateway accepts one active request. This setup does not prove every production service uses the same writer.

### Installed files and versions

| Item | SHA-256 at inspection |
|---|---|
| Installed /opt/arc-router-lab/native-au.mjs | a9b98f4584b8f6180a02aabcadd243acd494397d5fd77eea44e32a75a278244d |
| Installed /usr/local/lib/arc-billing/service.cjs | 7eae0e0d7319fe5b3dc7576ce8bd593485b5ec9e96aacd20328df38949a49a50 |
| Offline Worker rebuilt from merged source | a9b98f4584b8f6180a02aabcadd243acd494397d5fd77eea44e32a75a278244d |

The installed Worker matches the offline build. The installed billing service matches a fresh build of ui/e2e/billing-service.mjs from the same source, using the build command in [install-billing.ps1](../../support-lab/install-billing.ps1).

The two router processes use scripts/agent-lab/router.mjs under the Windows checkout at %USERPROFILE%\Documents\Codex\2026-12-22\not\platform-main. Preserve that checkout. The running billing service uses a separately installed bundle. Refreshing the UI cannot update that bundle.

## Repeating the offline test

The helper defaults to the combined preview at [5d5471d5](https://github.com/arcforgelabs/platform/commit/5d5471d5a99589cf6aac989fe6ad2e3be20151b7) in the checkout containing the script. A shallow clone may lack that commit. It ignores working-tree edits. The original source bundle and lockfile live in %USERPROFILE%\.codex\handoffs\platform6-au-20261224. The offline build uses ClawRouter v0.6.0 at f39c7dc32f0aebfbf9925bcf6d322b76b2a556b9, Node 24.24.0 and esbuild 0.28.2. Runtime checks use Node 26.13.1 and the installed Miniflare environment under /home/arcforge-local-pilot/.cache/arc-console/x64/full-app.

For a later reviewed commit with the same build layout, select it explicitly. This example uses the local origin/main reference. Check the printed commit before running. The command does not fetch updates.

~~~powershell
$repo = git rev-parse --show-toplevel
$sha = git -C $repo rev-parse origin/main
git -C $repo log -1 --oneline $sha
.\Test-ClawRouter.ps1 -Mode Offline -Repo $repo -Commit $sha
~~~

The four router checks run Scout through normal queue delivery and Pip through forced queue failure. Each runs once with a complete JSON reply and once with a streamed reply. Direct recovery only changes the path used to record usage. It never sends a second inference. The other tests cover altered account details, mismatched prices, incomplete streams, repeated receipts, competing reservations, day charges, invoice rollover and exchange rates.

For changes to the Console billing adapter, also run the following from the matching Platform checkout with its UI dependencies installed. These tests are separate from the helper. The worker suite needs an executable pnpm on PATH. On Windows a pnpm.cmd shim alone can cause “spawnSync pnpm ENOENT.”

~~~powershell
Push-Location ui
try {
  node --test e2e/private-billing.test.mjs
  pnpm exec vitest run worker/credits.test.ts worker/checkout.test.ts
} finally { Pop-Location }
~~~

The merge checks passed one private billing test and 47 Worker tests. If Worker source changes, rebuild and verify the generated Console bundle with scripts/console/check-bundle.sh in a separate checkout before submitting it.

### What the timing numbers mean

These reference results came from the earlier 499b601c test on this workstation. All numbers are milliseconds. The middle column shows the time that 95 out of 100 checks met or beat.

| Local step | Half | 95 out of 100 | 99 out of 100 |
|---|---:|---:|---:|
| Check cached funds and save a hold | 0.259 | 0.394 | 0.443 |
| Refresh with immediate fake replies and save a hold | 0.388 | 0.520 | 0.580 |
| Save both receipt parts after the model reply | 0.082 | 0.128 | 0.185 |

The test ran 50 warm-up pairs and 1,000 timed pairs. Each pair used one fresh meter handle followed by one cached request. SQLite wrote to disk. Simulated receipts used eight input tokens and one output token. The timed block excluded the app, router network, billing socket, real currency lookup, AWS and Metronome. The earlier Windows wallet test measured different code. Do not add the two sets of times together.

## Testing the combined lab later

### 1. Upgrade in a coordinated window

The 24 December upgrade is complete. Follow these steps for the next one.

The merged commit supplies the connector source. The later preview merge #2695 added the lab launchers and preview files to main. Read [the billing setup](../../support-lab/billing.md) on current main. The local guests, encrypted bindings and dependency caches still live on this workstation.

- Schedule an idle window with the preview owner. Record the existing hashes and outstanding holds. Keep the previous matching binaries and a consistent protected database backup. Do not copy keys or put customer data in logs.
- Prepare the matching router script, native Worker, billing service and inference_fx.py together. The new FX helper needs access to the original pinned daily rates. Review the combined lab launchers before use. Keep the existing encrypted bindings.
- Use the lab’s approved billing and router launchers. Never run two writers against credits.db. Check that a paired reservation receives paired=true before dispatch. The first receipt half returns queued=false. The second matching half returns queued=true.
- Run Status again. Check both service versions and the single preview. From the combined preview checkout run node ui/e2e/fixtures/full-lab-check.mjs for the read-only UI smoke check. This confirms the preview’s connections separately from billing.
- If verification fails, stop new requests. Preserve pending receipts and holds. Restore the prior matching services only after checking that they can read current state. Never overwrite newer usage with an old database snapshot.

### 2. Test sandbox billing without buying inference

The combined checkout’s scripts/support-lab/check-two-accounts --sandbox stops the shared writer temporarily and **writes sandbox records**. It may create Studio credit and posts synthetic charges. Use only in an approved window with the preview idle. Confirm the service resumes. This is a separate test of the billing writer. It cannot prove the paired router path by itself.

Record each account’s starting funds and existing pending charges. Use distinct transaction IDs. Verify that replaying one receipt does not reduce funds again, the other payer cannot use it, and the exact invoice and balance changes match. Do not clear an unmatched hold by hand. A closed invoice with pending usage may need manual investigation.

### 3. Measure the real delay

Agree on the environment, call count and maximum spend first. Start with existing read-only timings if available. For new tests, use an isolated preview with the approved Metronome binding and a fake model endpoint when only measuring credit checks. That mixed setup needs a separate test configuration. The supplied offline script does not contact Metronome.

Record these intervals for each request using one server ID. Use elapsed time from the same machine for each interval.

| Measure | Start | Stop |
|---|---|---|
| Customer wait before dispatch | Application sends request | Router begins provider request, using a joined trace with synchronized clocks |
| Credit check | Router sends reserve | Router gets the funded or denied reply |
| Metronome delay | Writer starts actual contract, balance or invoice read | Each read returns |
| Model time | Router sends to Bedrock | First response byte, then full reply |
| Settlement time | Complete reply available | Local receipt saved, then separately when Metronome reflects it |

The current timing log groups work into admission, inference and ledger. Admission includes the local socket and credit check. It cannot isolate Metronome alone. Add cache-hit and refresh markers plus individual read durations before comparing. Balance and invoice reads overlap, so adding their durations overstates the wait. Record only timings, result codes and non-secret request IDs.

Use the same account, prompt, model, token limit and route. For the cached group, repeat within 30 seconds. For the refresh group, wait more than 30 seconds without other traffic on that payer. Confirm the actual cache decision each time. Keep denied requests, timeouts and retries in separate counts. Report sample size and the 50th, 95th and 99th percentiles for each group. With only a few paid calls, report individual times instead of claiming a reliable tail estimate.

Never disable the prepaid hold on a real model call to create a comparison. A local mock baseline can measure the app and router alone. A paid end-to-end check additionally requires a spending limit and approved credentials. Confirm the final supplier bill separately. Metronome reflection does not prove the final AWS cost.

## If a check fails

- **Missing listener or socket** — inspect the named service and the existing preview. Avoid starting a duplicate lab.
- **Wrong Worker hash** — compare the installed and merged rows above. Stop on an unexpected digest. Do not replace the expected hash just to pass.
- **Offline package missing** — verify the handoff directory, WSL account, cached npm packages and Miniflare directory. A missing cache is a setup problem.
- **402 or 429** — check available credit and outstanding reservations for 402. Check whether the gateway is already handling a request for 429.
- **Timeout, partial stream or conflicting receipt** — preserve the reservation and investigate by ID. Retry delivery of the same verified billing event only. Repeating a chat can create a new charge.
