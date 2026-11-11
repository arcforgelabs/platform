# GitHub Apps: upstream counterparts and setup handover

Upstream openclaw/openclaw workflows act on GitHub through GitHub App tokens,
not the built-in `GITHUB_TOKEN`. Platform copies two of those workflows
(`labeler.yml`, `real-behavior-proof.yml`). This page names the Apps they use,
what each one does, and how to make the Platform counterparts.

## Live setup — 11 November 2026

Upstream uses one App pair (openclaw-barnacle 2729701, fallback 2971289) for
the bot jobs of every repository that needs one (openclaw/openclaw,
openclaw/clawhub). Platform follows it:
[Deploy #1022](https://github.com/arcforgelabs/platform/issues/1022) makes the
org pair and moves every repository to it.

| App | App ID | Repositories | State |
| --- | --- | --- | --- |
| `arcforgelabs-barnacle` | `5116230` | Selected: Platform and each repository with a bot job | Live |
| `arcforgelabs-barnacle-fallback` | `5711023` | The same | Planned |
| `arcforge-platform-bot` | `5705983` | `arcforgelabs/platform` only | Retire in #1022 Phase B |
| `arcforge-platform-bot-fallback` | `5706025` | `arcforgelabs/platform` only | Retire in #1022 Phase B |

The ids and keys are org Actions values with upstream's names: variables
`GH_APP_ID` and `GH_APP_ID_FALLBACK`, secrets `GH_APP_PRIVATE_KEY` and
`GH_APP_PRIVATE_KEY_FALLBACK`. Platform has no repository-level copies, so the
org values apply. [Deploy #979](https://github.com/arcforgelabs/platform/issues/979)
recorded the first, Platform-only pair.

Upstream runs these token steps on GitHub Actions runners.
Its public workflow source does not establish how maintainers registered the Apps.
The local gateway-only rule governs privileged provider writes, not every GitHub action.

## Upstream Apps (openclaw/openclaw main d8bc345)

| Upstream App | Private key secret | Used by | What it does | Platform |
| --- | --- | --- | --- | --- |
| App 2729701 (main bot, `openclaw-barnacle[bot]`) | `GH_APP_PRIVATE_KEY` | 14 workflows, among them `labeler.yml` and `real-behavior-proof.yml` | Mints a 1-hour token that adds labels and comments and reads team membership. A label added with an App token starts other workflows; a label added with `GITHUB_TOKEN` does not. | `arcforgelabs-barnacle` |
| App 2971289 (fallback bot) | `GH_APP_PRIVATE_KEY_FALLBACK` | 9 workflows, the same two among them | Runs only when the main App cannot mint a token (rate limit, revoked key, outage). | `arcforgelabs-barnacle-fallback` |
| Mantis App | `MANTIS_GITHUB_APP_PRIVATE_KEY` | 6 `mantis-*.yml` workflows | Live-proof bot for chat channels (Discord, Slack, web chat). | Not needed: Platform has no Mantis workflows. |
| ClawSweeper App | `CLAWSWEEPER_APP_PRIVATE_KEY` | `clawsweeper-dispatch.yml` and 3 release workflows | Review and sweep dispatch, release pushes. | Not needed while Platform is private: hosted admission refuses private repositories. Platform uses local review (`.agents/skills/platform-pr-maintainer/SKILL.md#platform-differences`). |

Upstream calls the main App pair **Barnacle**. Barnacle is not a separate
service: it is the workflow code in `openclaw/openclaw` (`auto-response.yml`,
`labeler.yml`, `stale.yml`) that runs as `openclaw-barnacle[bot]`
(`scripts/github/barnacle-state.mjs` maps App 2729701 to user 257215752 and
App 2971289 to user 264559031). The `openclaw/barnacle` repository address
opens the Hermit Discord bot, not this GitHub bot. Each repository owns its
own `auto-response.yml` and Barnacle rules; the App pair is shared. The
Arc Forge counterpart is the `arcforgelabs-barnacle` pair.

## What the Platform Apps change

| Workflow | Without an App | With the Apps |
| --- | --- | --- |
| `labeler.yml` | Labels with `GITHUB_TOKEN`. Labels cannot start other workflows. | Labels as `arcforgelabs-barnacle[bot]`, as upstream. A future workflow can react to a label. |
| `auto-response.yml` | Does not run: the job needs `GH_APP_ID`. | Runs upstream Barnacle rules as `arcforgelabs-barnacle[bot]` for outside authors. |
| `real-behavior-proof.yml` | Skips the maintainer-team lookup. Owners, members and collaborators are skipped anyway by the job condition. | Reads `arcforgelabs/maintainer` team membership, as upstream. |

Minimum function: nothing breaks without the Apps. Each token step is skipped
while its repository variable is empty, and each workflow falls back as the
table says. The Apps bring the two workflows to the upstream behaviour.

## Setup reference

#1022 holds the steps for the pair: create the fallback App with the same
permissions as `arcforgelabs-barnacle`, install both on the selected
repositories, and set the four org Actions values. Permissions, everything
else **No access**:

- Repository: Contents **Read-only**, Issues **Read and write**, Metadata
  **Read-only**, Pull requests **Read and write**. A repository whose release
  or merge job pushes needs Contents **Read and write** on the same pair.
- Organization: Members **Read-only**.
- Webhook off, no event subscriptions, installable only on this account.

Never report or copy a key. Each key goes from the download straight into its
org Actions secret, and the download is deleted: the secret is the only copy.
If a key is lost, generate a new one on the App page and replace the secret.

## After setup

- In `docs/secrets/register.toml`, row `barnacle-fallback-app-key` changes to
  `state = "live"` with `made` and `rotate_by` (at most 366 days).
- Readback: the next Platform Labeler run shows the `app-token` step passed
  and its labels come from `arcforgelabs-barnacle[bot]`.
