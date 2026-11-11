# GitHub Apps: upstream counterparts and setup handover

Upstream openclaw/openclaw workflows act on GitHub through GitHub App tokens,
not the built-in `GITHUB_TOKEN`. Platform copies two of those workflows
(`labeler.yml`, `real-behavior-proof.yml`). This page names the Apps they use,
what each one does, and how to make the Platform counterparts.

## Upstream Apps (openclaw/openclaw main d8bc345)

| Upstream App | Private key secret | Used by | What it does | Platform |
| --- | --- | --- | --- | --- |
| App 2729701 (main bot) | `GH_APP_PRIVATE_KEY` | 14 workflows, among them `labeler.yml` and `real-behavior-proof.yml` | Mints a 1-hour token that adds labels and comments and reads team membership. A label added with an App token starts other workflows; a label added with `GITHUB_TOKEN` does not. | `arcforge-platform-bot`, below |
| App 2971289 (fallback bot) | `GH_APP_PRIVATE_KEY_FALLBACK` | 9 workflows, the same two among them | Runs only when the main App cannot mint a token (rate limit, revoked key, outage). | `arcforge-platform-bot-fallback`, below |
| Mantis App | `MANTIS_GITHUB_APP_PRIVATE_KEY` | 6 `mantis-*.yml` workflows | Live-proof bot for chat channels (Discord, Slack, web chat). | Not needed: Platform has no Mantis workflows. |
| ClawSweeper App | `CLAWSWEEPER_APP_PRIVATE_KEY` | `clawsweeper-dispatch.yml` and 3 release workflows | Review and sweep dispatch, release pushes. | Not needed now: no ClawSweeper or release workflow here (platform#250 phase 3). |

## What the Platform Apps change

| Workflow | Without an App (today) | With the Apps |
| --- | --- | --- |
| `labeler.yml` | Applies path, size and maintainer labels with `GITHUB_TOKEN` while the App variables are empty. Those labels cannot start other workflows. Team membership is skipped when the token cannot read it. | Labels as `arcforge-platform-bot[bot]`, as upstream. A future workflow can react to a label, and the maintainer check can read the team. |
| `real-behavior-proof.yml` | Skips the maintainer-team lookup. Owners, members and collaborators are skipped anyway by the job condition. | Reads `arcforgelabs/maintainer` team membership, as upstream. |

Minimum function: nothing breaks without the Apps. Each token step is skipped
while its repository variable is empty, and each workflow falls back as the
table says. The Apps bring the two workflows to the upstream behaviour.

## Handover: create the two Apps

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
