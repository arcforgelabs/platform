# Contributing

## Choose the source repository

Work on [ClawHub plugins](extensions/README.md#update-an-existing-clawhub-plugin) here in Platform.
Both repositories are public. Use only made-up data.

Use [Platform Core](https://github.com/arcforgelabs/platform-core) for shared
console, other shared plugin and Linux desktop work. Start with a
[Core issue](https://github.com/arcforgelabs/platform-core/issues) and a branch
from Core `main`. Follow the [Core guide](https://github.com/arcforgelabs/platform-core/blob/main/CONTRIBUTING.md).
You can [try the console](https://github.com/arcforgelabs/platform-core/blob/main/ui/README.md#try-the-console-locally)
with sample data. You only need the Core checkout for that preview.

Work here for public configuration, customer data rules, infrastructure, live
services and deployment checks. Agent work lives in GitHub issues and pull requests.
If a change needs both projects, write a public example with made-up data.
Keep private steps and records outside both repositories.
Never copy a private issue, screenshot or log into a public report.

## Shared code from Platform Core

Check [platform-core.lock](platform-core.lock) before editing the console, plugins
or Linux desktop. The first line pins a commit in
[platform-core](https://github.com/arcforgelabs/platform-core). Each remaining
line names a file owned there. The console, Linux desktop, Chatwoot, Connector,
Coordinator and Flow build with files from this commit. Platform still
tracks files needed by release guards, frozen workspace installs, host
packaging and gateway setup. Keep private inputs out of public releases.

An hourly Codex task on the maintainer workstation checks Core `main` for
changes. It can group several merges into one private pull request. It
needs the workstation online. Check for an open update before starting
another. The same test and review rules apply to each update.

### Test the private build

Start from the Platform root in a clean checkout with Python 3 and Git.
Choose the group you need before running its usual development commands.

```sh
python3 -BI scripts/platform-core.py materialize ui
python3 -BI scripts/platform-core.py materialize plugins
python3 -BI scripts/platform-core.py materialize desktop
```

Both `ui` and `plugins` include the two files their tests share. Cleaning
either group removes both shared inputs. Assemble the group you need again
before running its tests. Gateway installs still read the Bitwarden package
from the checkout. Use `plugins` for local Bitwarden tests and manifest checks.

The first fetch caches the exact public revision in your user cache.
Later builds can read that source offline. Use `all` to prepare every group.
These are untracked build inputs. Stage private changes by name, never with
`git add .`. To remove the inputs before switching pins or branches, run
`python3 -BI scripts/platform-core.py clean all`. The tool stops on local
edits. Save them separately and resolve them before retrying. Bundle builds
and portable lab packaging assemble their own temporary copies. The lab
uses the narrower `lab` and `chatwoot` groups to keep unrelated files out
of the kit. Run [the Connector build](scripts/agent-lab/build-connector.ps1)
before installing the local agent lab.

Keep deployable snapshots self-contained. Use the reviewed commit to
assemble mixed source builds. For self-contained binaries, verify the
published package digest and build provenance before adopting a release.
A new Core revision never updates an installed package on its own.

### Update the pin by hand if needed

1. Change shared code in Core first. Use public examples only. Never copy a
   private diff or production data into a public PR.
2. After review and merge there, start with a clean Platform checkout. Run
   `python3 -BI scripts/platform-core.py update FULL_CORE_COMMIT_SHA`.
   This stages the pin and refreshes tracked copies only. Review both
   `git diff --cached` and the complete public diff between the old and new
   commits. Direct files do not appear in the private diff. Reassemble
   local inputs before building. Check the console bundle if inputs changed.
3. Run `python3 -BI scripts/platform-core.py check` to compare the index
   with Core. Open a private PR for integration checks and independent review.
   Revert the import commit to roll back both files and pin together.

New files are private by default. To adopt one, add its path to the sorted
lock. Check `group()` in [the importer](scripts/platform-core.py). Direct
paths must be absent from the private index. For other paths stage the exact
Core copy at the same path.
Review deletions, mode changes and ownership removals explicitly. Explain
any exception in the PR. Keep private deployment settings, migrations,
private dependency automation and release steps here. If a change needs private
details, separate that logic from the shared file before importing it.

For a new file in a shared directory, the PR warning lists paths that stay
private. Check whether a public-safe implementation belongs in Core first.
Never export the private tree. Review renames as an addition and a removal.

The Console and shared plugins use Core's package manifests and lockfiles.
Review their Dependabot proposals in Core, then import the reviewed revision.
Use the [grouped SDK refresh](https://github.com/arcforgelabs/platform-core/blob/main/extensions/README.md)
for OpenClaw changes. The [six ClawHub packages](.github/workflows/clawhub.yml)
live in Platform. Keep their source out of the Core lock.
Field is retired. Deputy stays out of routine builds and release choices
until its dependencies, tests and staging checks have been reviewed.
Run `python3 -BI scripts/platform-core.py materialize plugins` before working
with Deputy. Staging checks its source against Core and still requires a
clean Platform checkout for the package, importer and pin.

Regenerate
`ui/src/routeTree.gen.ts` with TanStack Router and `ui/theme/src/kc.gen.tsx`
with Keycloakify in each workspace. Review the generated diff with its inputs.
For vendor refreshes, use the upstream source and verify notices and checksums
in Core first. Import the complete reviewed set together.

Unrelated PRs can check tracked copies and reject private shadows offline.
A changed lock requires a fresh check against Core main history and passing
public test results. Release public plugins only from the approved Platform workflow after handover.
A missing source or mismatch stops the PR. CI never pushes to Core.

## Issue, PR, and contact routing

We follow [OpenClaw’s guide](https://github.com/openclaw/openclaw/blob/main/CONTRIBUTING.md)
where it fits. Use these forms for private work.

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
