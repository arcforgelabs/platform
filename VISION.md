# Arc Forge Platform Vision

An OpenClaw agent should do useful work without you having to keep it running. Arc Forge handles setup and upkeep, helps connect the tools you already use, and helps fix workflows when they break. You decide what the agent can access and when it has to ask.

We’re building for businesses first, but Platform isn’t just for businesses.

Start with the [README](README.md) for the repo map or the [contribution guide](CONTRIBUTING.md) if you’re making a change.

## Priorities, in order

1. **Keep access clear.** Show who can use or manage each Gateway, what an agent can do on its own, and what needs approval. Keep each customer’s data and credentials separate.
2. **Make the first run work.** Get from setup to a working agent. When setup fails, say what went wrong and what to do next.
3. **Make agents useful in daily work.** Connect the tools people already use. Show what ran, what failed, and how to pick up where it stopped.
4. **Make updates and restores boring.** Know what changed and where. Test restores rather than assuming a backup is enough.

## Security and operations

Console sign-in, Gateway access and host support are separate grants. Getting help does not grant blanket access.

- This repository holds the code that builds and runs Arc Forge Platform. Hardware inventory and records about specific machines belong in a separate system built for that purpose.
- Merging updates `main`. An authorized operator starts each deployment manually through its approved route ([Console code releases](docs/releasing.md#publish-console-code-before-v0) use GitHub Actions) and names the reviewed `main` commit, the target, and the Deploy record. Independent review and required checks still apply. Each deployment leaves an immutable record keyed to its commit.
- Agents work through pull requests and issues within the approved goal. Routine delivery does not need repeated approval.
- We rehearse rebuilding Platform from code, backups and the sealed recovery kit. Production does not depend on any one environment.
- No unencrypted secret value belongs in this repository.

See the [operations runbooks](docs/operations/README.md) for procedures.

## Following upstream

OpenClaw owns the assistant runtime. Platform owns configuration and supporting services. Use stock OpenClaw, its contracts and ecosystem tools where practical.

- Use the stock updater and preserve the user's chosen update channel. Use stock backup archives for portability; Platform owns access to managed storage, transfer and restore verification.
- Use supported configuration for defaults, plugins for integrations and skills for repeatable agent work. Reuse shared workflows where their contracts fit. Keep Platform-specific access, deployment and recovery rules here.
- Propose broadly useful fixes and contracts upstream with approval. For each necessary difference, record why it exists, who owns it and what would let us retire it. For GitHub workflow differences, use the [alignment register](docs/github-alignment/register.toml).

## What we won't do (for now)

- We won't build a competing assistant runtime
- We wont create a competing agent control interface
- Make it hard to take your agents data elsewhere.

See the [build board handover](docs/handover/build-board.md) for progress tracking.
