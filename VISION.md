# Arc Forge Platform Vision

Run an OpenClaw agent without setting up a server. If you already run OpenClaw, connect it without moving it.

Choose **Cloud (Recommended)** if you want Arc Forge to run the Gateway. Choose **Local** if you run the Gateway and want to keep it where it is. We help with the agent and the tools it uses, not just the server.

We’re building for businesses first. The first job is to get an agent doing useful work in the tools a team already uses. You don’t need to be a business to use Platform.

Start with the [README](README.md) for the repo map or the [contribution guide](CONTRIBUTING.md) if you’re making a change.

## Priorities, in order

1. **Keep access clear.** Show who can use or manage each Gateway, what an agent can do on its own, and what needs approval. Keep each customer’s data and credentials separate.
2. **Make the first run work.** Get from setup to a working agent on Cloud or Local. When setup fails, say what went wrong and what to do next.
3. **Make agents useful in daily work.** Connect the tools people already use. Show what ran, what failed, and how to pick up where it stopped.
4. **Make updates and restores boring.** Know what changed and where. Test restores rather than assuming a backup is enough.

## Security and operations

Console sign-in, Gateway access and host support are separate grants. Connecting a Local Gateway does not give Arc Forge host-management access. Getting help does not grant blanket access.

- This repository is the source of truth for Arc Forge infrastructure. Every provider resource, cluster workload and host setting we operate should be defined in code here.
- Production changes come from merged pull requests with independent review and required checks. An admitted operator cuts each deployment separately from reviewed main source for a named target and Deploy record. Merge alone never deploys. Each deploy leaves an immutable record keyed by commit.
- Agents work through pull requests and issues within the approved goal. Routine delivery does not need repeated approval. Samuel decides new scope, secret-access grants and high-level security operations that require his YubiKey.
- We rehearse rebuilding production from this repository, backups and the sealed recovery kit. Production does not depend on any one workstation. No unencrypted secret value belongs in this repository.

See the [operations runbooks](docs/operations/README.md) for procedures.

## Following upstream

OpenClaw owns the assistant runtime. Platform owns enrollment, billing, managed operations and support. Use stock OpenClaw and its supported contracts where practical so customers can take on more control without changing runtimes.

- Use the stock updater and preserve the owner's chosen update channel. Use stock backup archives for portability; Platform owns access to managed storage, transfer and restore verification.
- Use supported configuration for defaults, plugins for integrations and skills for repeatable agent work. Reuse shared workflows where their contracts fit. Keep Platform-specific access, deployment and recovery rules here.
- Propose broadly useful fixes and contracts upstream with approval. For each necessary difference, record why it exists, who owns it and what would let us retire it. For GitHub workflow differences, use the [alignment register](docs/github-alignment/register.toml).

## What we won't do

We won't build a competing assistant runtime, require Arc Forge hosting to use OpenClaw, or keep customers by making it hard to leave.

See the [build board handover](docs/handover/build-board.md) for progress tracking.
