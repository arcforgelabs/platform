# Arc Forge Platform

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/link-preview/arc-forge-link-preview-3a-dark-1200x630.png">
    <img src="docs/brand/link-preview/arc-forge-link-preview-3c-light-1200x630.png" width="420" alt="Arc Forge">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/arcforgelabs/platform/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/arcforgelabs/platform/ci.yml?branch=main&amp;style=flat-square&amp;label=CI" alt="Build and test status"></a>
  <a href="https://github.com/arcforgelabs/platform/issues"><img src="https://img.shields.io/github/issues/arcforgelabs/platform?style=flat-square" alt="Open issues"></a>
</p>

**There are many ways to make [OpenClaw](https://github.com/openclaw/openclaw) simpler. This is ours.**

OpenClaw gives you an AI agent that can work with the tools you already use.
We handle setup and upkeep so you can get to work faster.

**Sign in once.** See the agents you have access to in one place. Pick the one you want to work with.

**Need a hand?** Choose **Contact support** in the console. A person on our team can help you get set up or work out what went wrong.

[Open the console](https://platform.arcforge.au) · [Explore the plugins](extensions/README.md) · [See what we’re building](VISION.md) · [Contribute](CONTRIBUTING.md)

## Get started

**Already have access?** In the console, choose a card to open an OpenClaw gateway. That’s where your agents run.

You choose which tools your agent can use and when it needs to ask you first.
If your agent needs to sign in to a website, the [Bitwarden plugin](extensions/bitwarden/README.md) can fill in the form without showing the agent your password.

**Want to try a change locally?** Start with the [local console guide](ui/README.md#combined-local-console).
You’ll need Ubuntu on x86-64 with systemd. On Windows, use Ubuntu through WSL. The full preview needs the
[agent lab](scripts/agent-lab/README.md) and [support lab](scripts/support-lab/README.md).
Use made-up data and keep production keys out of your setup.

## What lives here

| If you want to… | Start here |
| --- | --- |
| Change what people see when they sign in | [Console and sign-in theme](ui/README.md) |
| Connect a tool to an agent | [Plugins](extensions/README.md) |
| Work on the desktop an agent uses | [Linux desktop](components/openclaw-linux-desktop/README.md) |
| See how a new server is set up | [Build options](catalogue/README.md), [OpenTofu](tofu/) and [Ansible](ansible/) |
| Find the tool versions and checksums | [Version list](versions.yaml) |
| See how the parts fit together | [System maps](docs/architecture/maps/README.md) and [operations guides](docs/operations/README.md) |

## Contribute

Read the [contribution guide](CONTRIBUTING.md#build-and-edit-in-platform) to pick a project and run its checks.
We track work in [issues](https://github.com/arcforgelabs/platform/issues) and group related tasks into [milestones](https://github.com/arcforgelabs/platform/milestones).

**This repository is public.** Keep customer details, staff approvals and secrets out of code, screenshots, issues and logs.
Use the [guide to public and private data](docs/code-data-contract.md) and [report security problems privately](SECURITY.md).

## How changes go live

Merging a pull request does not deploy it. An operator chooses the reviewed version and target, checks the plan and records the deployment.
See [Console code releases](docs/releasing.md#publish-console-code-before-v0), [gateway approvals](docs/gateway-access.md#manual-deployment-cuts) and [how we track changes](docs/tracking.md).

For maintenance, start with the [operator handover](docs/handover/README.md), [OpenClaw recovery](docs/operations/openclaw-maintenance.md) or [server retirement](docs/operations/server-retirement.md).
