# Arc Forge Platform Vision

**Arc Forge helps businesses, families and individuals put OpenClaw to work.** We build for businesses first because we expect them to see a direct financial return from work their agents help them do. That gives them a reason to pay us and gives us a way to keep building and supporting the platform for everyone.

We make OpenClaw easier to use without making it less capable or less yours. We can set it up, run it, help it fit the way you work or live, and be there when you need help with the agent—not just the server. You can get more hands-on whenever you want, on our platform or on infrastructure you choose.

## Priorities

1. **Protect customer control and data.** Make permissions clear and keep customer data and credentials separate. Safe defaults should prevent surprises, not impose arbitrary limits.
2. **Make setup and daily use reliable.** Choose Cloud when you want Arc Forge to operate the Gateway, or Local when you want to connect a Gateway you operate yourself.
3. **Help agents do useful work.** Connect them to the tools and routines people already use. Make it clear what the agent can do on its own, what needs approval and who can help when a workflow stops working.
4. **Make changes and recovery dependable.** Know what changed and where, and prove that it can be recovered before expanding the service.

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

See the [README](README.md) for the repository map and the [build board handover](docs/handover/build-board.md) for progress tracking.
