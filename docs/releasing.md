# Release policy

Platform follows the upstream OpenClaw release model: dev, beta and stable
channels from one `main` branch. Platform does not use extended-stable.
Upstream sources, read at openclaw/openclaw main
[`5fecd06`](https://github.com/openclaw/openclaw/tree/5fecd066ad5fd78ffe3a38cf25cc2cae73e71f21)
on 10 November 2026:

- [Release policy](https://github.com/openclaw/openclaw/blob/5fecd066ad5fd78ffe3a38cf25cc2cae73e71f21/docs/reference/RELEASING.md)
- [Release channels](https://github.com/openclaw/openclaw/blob/5fecd066ad5fd78ffe3a38cf25cc2cae73e71f21/docs/install/development-channels.md)
- [Release preparation](https://github.com/openclaw/openclaw/blob/5fecd066ad5fd78ffe3a38cf25cc2cae73e71f21/.agents/skills/release-openclaw-maintainer/references/preparation.md)
  and [backports](https://github.com/openclaw/openclaw/blob/5fecd066ad5fd78ffe3a38cf25cc2cae73e71f21/.agents/skills/release-openclaw-maintainer/SKILL.md#backports-and-new-fixes)

A merge never deploys and never releases.

## Who uses which channel

Samuel decided on 11 November 2026:

| Who | Channel |
| --- | --- |
| Arc Forge's own infrastructure: the gateway, sign-in, payments, maintenance and every other Platform deploy | **Dev**: a chosen `main` commit. |
| Customers who sign in to Arc Forge services | Whatever Arc Forge deploys, so dev. |
| Outside users of this repository, when it is open source | Beta or stable tags, by their choice. |

Beta and stable tags are for outside users. Arc Forge cuts them by hand, when
the features deserve one. Arc Forge does not deploy its own infrastructure
from them.

The OpenClaw update channel on a customer box is a separate thing. A new
customer box installs OpenClaw stable by default. The customer may change it.

## Release channels

| Channel | Source | Cut |
| --- | --- | --- |
| Dev | A `main` commit. Not a release. | Whenever Arc Forge deploys: name the commit on the Deploy record. |
| Beta | Tag `vYYYY.M.N-beta.K` on branch `release/YYYY.M.N`. | By hand, when new features deserve a beta. |
| Stable | Tag `vYYYY.M.N` on the same branch. | By hand, when a beta has proved itself. |

## Version naming

| Release | Example | Git tag |
| --- | --- | --- |
| Stable | `2026.11.1` | `v2026.11.1` |
| Beta | `2026.11.1-beta.2` | `v2026.11.1-beta.2` |
| Stable fix | `2026.11.2` | `v2026.11.2` |
| Dev | none | none: name the `main` commit |

- A version is `year.month.number`, with no leading zeros.
- The number is a train counter in the month. It is not the day of the month.
- A new train takes the highest stable or beta number plus one, and starts at `-beta.1`.
- `K` in `-beta.K` counts the betas of one train.
- A stable fix gets the next free number. Do not add a fourth part or a numeric suffix.
- Do not use `-alpha`, `-rc` or `-next`.
- Tags are annotated, never moved and never deleted. A fix always gets a new version.
- Dev has no version. Name a dev build by its full commit.

## Dev deploys

Every Platform deploy is a dev deploy: an operator picks a reviewed `main`
commit and runs the existing gateway command with a Deploy record
([tracking](tracking.md), [gateway access](gateway-access.md#manual-deployment-cuts)).
A weekly dev deploy may be automated later. That needs its own decision,
because no merge may start a deploy.

The sign-in theme JAR is released by the manual workflow Accounts Theme Release attaches it to a
platform release `accounts-theme-v<version>` (not a `v*` tag), and the
Keycloak roles pin its SHA-256. See `ui/theme/README.md`, Deploy.

## Cut a beta

1. Pick one `main` commit with a green `platform/ci-gate`.
2. Create `release/YYYY.M.N` at that commit.
3. Tag the same commit `vYYYY.M.N-beta.1` (annotated, `git tag -a`).
4. Make a GitHub pre-release for the tag.

After the cut, the branch base never moves. To take newer `main` features, cut the next train.

## Fixes only

A release branch takes fixes to features that the train already holds. New
features stay on `main` for the next train.

1. Merge the fix to `main` first.
2. Open a pull request to `release/YYYY.M.N` with `git cherry-pick -x <main commit>`, one fix per pull request.
3. When it merges, tag `vYYYY.M.N-beta.K+1` (before stable) or the next free stable number (after stable).

Upstream pushes cherry-picks to the release branch directly. Platform keeps a
pull request and `platform/ci-gate` on release branches, so a tag never holds
code that skipped the required check.

## Promote to stable

Tag the last good beta commit `vYYYY.M.N` and make a GitHub release for it.
Do not change the code between the last beta and stable.

## Cadence

Upstream sets no fixed cadence. In October 2026 a beta train started about once
a week, and stable followed 5 to 18 days after the first beta of its train.
Platform cuts beta and stable when the features deserve it, with no timer.

## Protection

`tofu/github` holds two rulesets:

- **release branches** (`refs/heads/release/*`): no delete, no force push,
  squash pull requests only, `platform/ci-gate` required.
- **release tags** (`refs/tags/v*`): no delete, no move. No bypass.

## What Platform does not copy

- Extended-stable (numbers 33 and up): not used.
- npm dist-tags, Full Release Validation and the release orchestration scripts:
  Platform publishes no package. The Git tag is the release.
- Signed tags: upstream signs release tags. Platform tags are annotated only
  until a signing key is set up.
