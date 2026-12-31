# Contributing

## Where to edit code

Work on [ClawHub plugins](extensions/README.md#update-an-existing-clawhub-plugin) here in Platform.
You can build the console, plugins and Linux desktop from one Platform checkout.
Before editing a file, check [the shared file list](platform-core.lock).
For a listed file, make the change in [Core](https://github.com/arcforgelabs/platform-core)
and follow the import steps below. Edit all other files here.

**Platform and Core are public.** Use Platform for infrastructure code,
integration tests and deployment tools. Use made-up examples in both repos.
Store customer records, settings, staff logs and approvals privately. Draft PRs, deleted lines and old edits can expose the original text.
Keep private links out of public reports. See the
[code and data contract](docs/code-data-contract.md).

## Shared code from Platform Core

The first line of [platform-core.lock](platform-core.lock) names the exact
Core commit used for review. Each line below it names a file that must match
that commit. Platform tracks these files so builds can use them directly.
The empty [remaining list](platform-core.remaining) means no extra sources
need to be downloaded. Keep it empty during the transition.

### Test the Platform build

Use a clean checkout. Follow [the console guide](ui/README.md) or choose a
[plugin](extensions/README.md) and run its tests. Use made-up data.
Run [the Connector build](scripts/agent-lab/build-connector.ps1) before
installing the local agent lab. To check the console bundle, run
`scripts/console/check-bundle.sh` from the repository root.

### Update the pin by hand if needed

1. Change shared code in Core first. Use public examples only. Never copy a
   private diff or production data into a public PR.
2. After review and merge there, start with a clean Platform checkout. Run
   `python3 -BI scripts/platform-core.py update FULL_CORE_COMMIT_SHA`.
   This stages the pin and refreshes tracked copies only. Review both
   `git diff --cached` and the complete public diff between the old and new
   commits. Check the console bundle if inputs changed.
3. Run `python3 -BI scripts/platform-core.py check` to compare the index
   with Core. Open a Platform PR for integration checks and independent review.
   Revert the import commit to roll back both files and pin together.

New files belong to Platform by default. To share a file, add its path to
the sorted list and stage the exact Core copy at the same path. Review
changes to names, file permissions and ownership in the PR.

Review dependency updates for listed files in Core. Keep each package and
its lockfile together. The [six ClawHub packages](.github/workflows/clawhub.yml)
belong to Platform and must stay out of the Core list. Follow the
[release guide](docs/operations/clawhub-release.md) before publishing.
Field is retired. Deputy stays out of routine builds and releases.

Regenerate
`ui/src/routeTree.gen.ts` with TanStack Router and `ui/theme/src/kc.gen.tsx`
with Keycloakify in each workspace. Review the generated diff with its inputs.
For vendor refreshes, use the upstream source and verify notices and checksums
in Core first. Import the complete reviewed set together.

Unrelated PRs can check tracked copies offline.
A changed lock requires a fresh check against Core main history and passing
public test results.
A missing source or mismatch stops the PR. CI never pushes to Core.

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
