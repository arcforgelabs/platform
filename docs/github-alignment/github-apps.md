# GitHub Apps: upstream counterparts and setup handover

Upstream openclaw/openclaw workflows act on GitHub through GitHub App tokens,
not the built-in `GITHUB_TOKEN`. Platform copies two of those workflows
(`labeler.yml`, `real-behavior-proof.yml`). This page names the Apps they use,
what each one does, and how to make the Platform counterparts.

## Live setup — 11 November 2026

[Deploy #979](https://github.com/arcforgelabs/platform/issues/979) records the two Apps.
Samuel approved a one-time browser setup exception to the gateway-only write rule.
This does not authorize future settings writes outside the gateway route.

| App | App ID | Installation ID | Repository |
| --- | --- | --- | --- |
| `arcforge-platform-bot` | `5705983` | `180725674` | `arcforgelabs/platform` only |
| `arcforge-platform-bot-fallback` | `5706025` | `180726213` | `arcforgelabs/platform` only |

Both Apps have the permissions below, with webhooks off and no event subscriptions.
Both Actions ID variables and private-key secrets are set.
Each App minted a scoped token and read active `maintainer` team membership.
Each token listed only `arcforgelabs/platform`; both test tokens were then revoked.
Temporary private-key downloads and transfer copies were removed.
The next PR must verify App-token use in the real Labeler workflow.

Upstream runs these token steps on GitHub Actions runners.
Its public workflow source does not establish how maintainers registered the Apps.
The local gateway-only rule governs privileged provider writes, not every GitHub action.

## Upstream Apps (openclaw/openclaw main d8bc345)

| Upstream App | Private key secret | Used by | What it does | Platform |
| --- | --- | --- | --- | --- |
| App 2729701 (main bot, `openclaw-barnacle[bot]`) | `GH_APP_PRIVATE_KEY` | 14 workflows, among them `labeler.yml` and `real-behavior-proof.yml` | Mints a 1-hour token that adds labels and comments and reads team membership. A label added with an App token starts other workflows; a label added with `GITHUB_TOKEN` does not. | `arcforge-platform-bot`, below |
| App 2971289 (fallback bot) | `GH_APP_PRIVATE_KEY_FALLBACK` | 9 workflows, the same two among them | Runs only when the main App cannot mint a token (rate limit, revoked key, outage). | `arcforge-platform-bot-fallback`, below |
| Mantis App | `MANTIS_GITHUB_APP_PRIVATE_KEY` | 6 `mantis-*.yml` workflows | Live-proof bot for chat channels (Discord, Slack, web chat). | Not needed: Platform has no Mantis workflows. |
| ClawSweeper App | `CLAWSWEEPER_APP_PRIVATE_KEY` | `clawsweeper-dispatch.yml` and 3 release workflows | Review and sweep dispatch, release pushes. | Not needed while Platform is private: hosted admission refuses private repositories. Platform uses local review (`.agents/skills/platform-pr-maintainer/SKILL.md#platform-differences`). |

Upstream calls the main App pair **Barnacle**. Barnacle is not a separate
service: it is the workflow code in `openclaw/openclaw` (`auto-response.yml`,
`labeler.yml`, `stale.yml`) that runs as `openclaw-barnacle[bot]`
(`scripts/github/barnacle-state.mjs` maps App 2729701 to user 257215752 and
App 2971289 to user 264559031). The `openclaw/barnacle` repository address
opens the Hermit Discord bot, not this GitHub bot. In Platform, the
`arcforge-platform-bot` pair is the Barnacle counterpart.

## What the Platform Apps change

| Workflow | Without an App | With the Apps |
| --- | --- | --- |
| `labeler.yml` | Labels with `GITHUB_TOKEN`. Labels cannot start other workflows. | Labels as `arcforge-platform-bot[bot]`, as upstream. A future workflow can react to a label. |
| `auto-response.yml` | Does not run: the job needs `GH_APP_ID`. | Runs upstream Barnacle rules as `arcforge-platform-bot[bot]` for outside authors. |
| `real-behavior-proof.yml` | Skips the maintainer-team lookup. Owners, members and collaborators are skipped anyway by the job condition. | Reads `arcforgelabs/maintainer` team membership, as upstream. |

Minimum function: nothing breaks without the Apps. Each token step is skipped
while its repository variable is empty, and each workflow falls back as the
table says. The Apps bring the two workflows to the upstream behaviour.

## Setup reference

The Apps above already exist. Do not repeat creation.
The one-time exception is not standing authority for this procedure.

Do the same steps twice: first for `arcforge-platform-bot`, then for
`arcforge-platform-bot-fallback`. Values for the fallback App are in brackets.

1. Open https://github.com/organizations/arcforgelabs/settings/apps/new.
2. GitHub App name: `arcforge-platform-bot` (`arcforge-platform-bot-fallback`).
3. Homepage URL: `https://github.com/arcforgelabs/platform`.
4. Webhook: clear **Active**. No webhook URL or secret.
5. Repository permissions, everything else **No access**:
   - Contents: **Read-only**
   - Issues: **Read and write**
   - Metadata: **Read-only** (GitHub sets it)
   - Pull requests: **Read and write**
6. Organization permissions, everything else **No access**:
   - Members: **Read-only**
7. Account permissions: none.
8. Where can this GitHub App be installed: **Only on this account**.
9. Select **Create GitHub App**.
10. On the App's General page, copy the **App ID** (a number).
11. Under **Private keys**, select **Generate a private key**. The browser
    downloads a `.pem` file.
12. Select **Install App**, then **arcforgelabs**, then **Only select
    repositories**, then `arcforgelabs/platform`. Select **Install**.
13. Open https://github.com/arcforgelabs/platform/settings/variables/actions
    and select **New repository variable**:
    name `GH_APP_ID` (`GH_APP_ID_FALLBACK`), value the App ID from step 10.
14. Open https://github.com/arcforgelabs/platform/settings/secrets/actions
    and select **New repository secret**:
    name `GH_APP_PRIVATE_KEY` (`GH_APP_PRIVATE_KEY_FALLBACK`), value the full
    contents of the `.pem` file, including the BEGIN and END lines.
15. Delete the downloaded `.pem` file. The Actions secret is the only copy. If
    it is lost, generate a new key on the App page and replace the secret.

Report back, for each App: its name, App ID, creation date, and that the
installation lists only `arcforgelabs/platform`. Never report the key.

## After setup

- In `docs/secrets/register.toml`, rows `github-bot-app-key` and
  `github-bot-app-fallback-key` change to `state = "live"` with `made` and
  `rotate_by` (at most 366 days).
- Readback: `gh api repos/arcforgelabs/platform/actions/variables` lists both
  variables; the next pull request's Labeler run shows the `app-token` step
  passed and its labels come from `arcforge-platform-bot[bot]`.
