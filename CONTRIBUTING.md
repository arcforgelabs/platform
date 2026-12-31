# Contributing

## Build and edit in Platform

Start from a clean Platform checkout. Edit the console, Linux desktop and plugins
here. Keep each package and its lockfile together. Use the [console guide](ui/README.md)
or choose a [plugin](extensions/README.md) and run its tests.
Run `scripts/console/check-bundle.sh` to check the console bundle.
For a local agent lab, [build Connector](scripts/agent-lab/build-connector.ps1) first.

**This repository is public.** Use made-up examples in tests, screenshots and logs.
Keep customer records, live settings and staff approvals private. Draft pull requests,
deleted lines and old commits can still expose data. See the [code and data contract](docs/code-data-contract.md).

Regenerate `ui/src/routeTree.gen.ts` with TanStack Router and
`ui/theme/src/kc.gen.tsx` with Keycloakify. Review generated files alongside
their inputs. When updating vendor files, verify the upstream checksums
and keep the license notices.

Follow the [release guide](docs/operations/clawhub-release.md) before publishing.
Field is retired. Deputy stays out of routine builds and releases.

## Issue, PR, and contact routing

We follow [OpenClaw’s guide](https://github.com/openclaw/openclaw/blob/main/CONTRIBUTING.md)
where it fits. Use these forms for public reports. Remove sensitive details first.

| Situation | Use | Required evidence |
| --- | --- | --- |
| Bug, regression, crash or wrong behaviour | Bug report form | Repro steps, expected and actual behaviour, version, OS, model and provider route when relevant, logs or screenshots, impact |
| Wrong, missing or contradictory docs | Docs bug report form | Docs path or URL, verification steps, expected and actual content, impact, evidence |
| New capability or improvement | Feature request form | Problem, proposed solution, alternatives, impact, examples, whether you will open the PR |
| Security issue | This repo's `SECURITY.md`; without one, the [Arc Forge security policy](https://github.com/arcforgelabs/.github/blob/main/SECURITY.md) | Never paste a credential, in full or in part |
| Defect in OpenClaw itself | The upstream repo's own forms and `CONTRIBUTING.md` | What upstream asks for, in its language (American English for OpenClaw) |
| PR for an existing or new issue | `.github/pull_request_template.md` | Visible `Closes #<issue>` or `Related: #<issue>`, then the four sections below |

The forms in `.github/ISSUE_TEMPLATE/` are copies of upstream OpenClaw's. Answer every field from observed evidence. Where the evidence does not answer a field, write exactly `NOT_ENOUGH_INFO`. File one issue per report, and reuse an open issue rather than file a duplicate. Without the web form (for example `gh issue create`), use each field label as a `###` heading in the body.

For agent-authored or non-trivial work, create or reuse the issue first, then open the PR against it. Do not tag people to route work; the forms and labels do that.

## Pull request body

Use `.github/pull_request_template.md` and keep the body current:

- **What Problem This Solves** — the concrete problem and when it happens.
- **User Impact** — what someone can now do, or a plain statement that there is no user-visible change.
- **Why This Change Was Made** — the shipped solution and any boundary that matters.
- **Evidence** — the command, commit, result, and what was not run. Screenshots show the real product. Placeholder text does not count.

Edit the pull request body when someone asks for more proof. A review comment can point at that edit. The body stays the record. Maintainer authorship does not remove this requirement.
