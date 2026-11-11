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

A merge never deploys and never releases. Every deploy stays a manual operator
cut with a Deploy record ([tracking](tracking.md), [gateway access](gateway-access.md#manual-deployment-cuts)).

## Release channels

| Channel | Source | Who takes it |
| --- | --- | --- |
| Dev | The moving head of `main`. Not a release. | Test boxes, by hand, for proof. |
| Beta | Tag `vYYYY.M.N-beta.K` on branch `release/YYYY.M.N`. | The beta ring, first. |
| Stable | Tag `vYYYY.M.N` on the same branch. | The stable ring, after beta. |

The boxes in each ring are listed in [Rings](#rings).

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

## Cadence

Upstream sets no fixed cadence. In October 2026 a beta train started about once
a week, and stable followed 5 to 18 days after the first beta of its train.
Platform uses the same rhythm as a target, not as a timer:

1. Cut a new train from `main` about once a week, when `main` has changes for users.
2. Promote to stable after about one week on the beta ring with no open blocker.

## Cut a train

1. Pick one `main` commit with a green `platform/ci-gate`.
2. Create `release/YYYY.M.N` at that commit.
3. Tag the same commit `vYYYY.M.N-beta.1` (annotated, `git tag -a`).
4. Deploy the tag to the beta ring: one Deploy record per job, with the tag and its commit.

After the cut, the branch base never moves. To take newer `main` features, cut the next train.

## Fixes only

A release branch takes fixes to features that the train already holds. New
features stay on `main` for the next train.

1. Merge the fix to `main` first.
2. Open a pull request to `release/YYYY.M.N` with `git cherry-pick -x <main commit>`, one fix per pull request.
3. When it merges, tag `vYYYY.M.N-beta.K+1` (before stable) or the next free stable number (after stable).

Upstream pushes cherry-picks to the release branch directly. Platform keeps a
pull request and `platform/ci-gate` on release branches, because the gateway
job scripts run the tagged code as root. An urgent fix may land on the release
branch first; it then needs a forward-port pull request to `main` in the same day.

## Promote to stable

Tag the last good beta commit `vYYYY.M.N`, then deploy it to the stable ring.
Do not change the code between the last beta and stable.

## Deploy a release

Every gateway job script takes `main`, a 40-character commit on `main`, or a
release tag:

    sudo -n platform-role-self v2026.11.1-beta.1

The script reads the tag's commit once and refuses it unless
`release/YYYY.M.N` holds that commit. It prints the commit; record the tag and
the commit on the Deploy record.

## Rings

Proposed; Samuel decides the lists.

| Ring | Boxes |
| --- | --- |
| Beta | Internal: prod-arc-haven, prod-arc-haven-02 (the team server) and test boxes. |
| Stable | prod-forge-gateway and every other gateway job target: Work, Family and customer boxes. |

The OpenClaw update channel on a box (`update.channel` in its golden config) is
a separate choice from this Platform release channel.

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
