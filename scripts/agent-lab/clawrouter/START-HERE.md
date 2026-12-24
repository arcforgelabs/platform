# Start here — ClawRouter local handoff

Read the [local setup and testing guide](ClawRouter-local-guide.md) before using the [PowerShell helper](Test-ClawRouter.ps1). This guide covers the Windows workstation with Ubuntu WSL. GitHub holds the code and instructions. The running guests, encrypted service bindings, offline source bundle and package caches stay on the workstation.

## What has shipped

- [PR #2696](https://github.com/arcforgelabs/platform/pull/2696) merged per-request billing. [PR #2695](https://github.com/arcforgelabs/platform/pull/2695) merged the combined preview and launchers. Start from current main. Old local patch exports predate review fixes.
- The lab was upgraded on 24 December 2026 at 05:55 UTC. It now runs the per-request Worker and billing service, including the [PR #2699](https://github.com/arcforgelabs/platform/pull/2699) upgrade fix. No charge had gone through the new build when checked at 11:26 UTC. Compare the current hashes with the guide before relying on this. Preserve the shared checkout and avoid a second preview.
- The offline checks passed on 5d5471d5. They cover the Worker and meter with fake services. They do not verify live Metronome latency or live charges through the installed billing service. The original OpenAI wallet benchmark and risk policy were separate experiments.

## Resume locally

Run these commands in PowerShell 7 from the root of a trusted Platform checkout. The helper uses the known combined preview commit by default. For a later reviewed commit, use the guide’s explicit commit option.

~~~powershell
git status -sb
git fetch origin main
git log -1 --oneline origin/main
.\scripts\agent-lab\clawrouter\Test-ClawRouter.ps1 -Mode Status
.\scripts\agent-lab\clawrouter\Test-ClawRouter.ps1 -Mode Offline
~~~

Read the [agent lab setup](../README.md), [billing service setup](../../support-lab/billing.md), [meter safeguards](../../billing/bedrock-meter.md) and [Australian Bedrock route](../../clawrouter/bedrock-au.md). Run the private billing and checkout tests listed in the guide from a checkout matching the candidate.

## Remaining work

1. For any later upgrade, coordinate an idle window before replacing shared services. Preserve outstanding holds. Upgrade the router, Worker, billing service and exchange-rate helper together.
2. Verify both payers, including incomplete streams and safe retries. The sandbox check changes balances and briefly stops billing. Local chats can spend real AWS money. Obtain approval for interruptions, writes or spend before those tests. Use the installed credential launchers. Keep secrets out of logs.
3. Measure how long the app waits before model dispatch. Separate cached funds from actual Metronome lookups. Record each read and the complete credit check, then report the median, 95th and 99th percentiles. The guide explains the timing boundaries.
4. Verify final AWS charges separately. Metronome balance changes alone cannot establish supplier cost.

This handoff does not authorize production changes.
