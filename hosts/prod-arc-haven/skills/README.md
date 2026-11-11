# Haven Gateway skills (Arc)

This file records where Arc's Gateway on prod-arc-haven gets its agent skills.
It replaces `servers/prod-arc-haven/gateway-skills.md` in the retired
`arcforgelabs/infrastructure` repository. Sources: platform#1001 and the
[audit page](https://claude.ai/artifact/Vfqnqsc5nJao7ZvhXhCaYF).

State on 11 November 2026, after the cleanup in #1001. OpenClaw finds 153 skills
here, and 120 of them are visible to the model. OpenClaw reads seven skill roots.
When two roots hold the same name, the higher root wins.

| Root | What it holds | How it updates |
| --- | --- | --- |
| 1 Workspace `~/.openclaw/workspace/skills` | `explainer`, `openclaw-managed-update`, `openclaw-google`, `local-clawsweeper-review` (held) | None. These are frozen copies. |
| 2 Project agent `<workspace>/.agents/skills` | Empty. A session in a platform checkout loads that checkout's `.agents/skills`. | Dependabot (vendor/openclaw submodule) |
| 3 Personal `~/.agents/skills` | The nine [openclaw/agent-skills](https://github.com/openclaw/agent-skills) skills as symlinks; 14 Cloudflare copies; 2 personal symlinks | `git pull` in the checkout (see below) |
| 4 Managed `~/.openclaw/skills` | A second `openclaw-google`, with no source stamp and different text | None |
| 5 Workshop | 54 active learned skills (99 archived, 1 draft) | Arc learns them. They are local only. |
| 6 Bundled | Skills that ship with the OpenClaw package | Gateway update |
| 7 Extra directory | `~/repos/arc-forge-gateway-skills/components/skills`, a derived copy of the retired arc-forge-tools repo | None |

## Shared skills (openclaw/agent-skills)

- Checkout: `/home/deploy/repos/openclaw-agent-skills`, on `main` at `16121cf` on 11 November 2026.
- Install: `scripts/install-skills` with its defaults (symlinks in `~/.agents/skills`). This is the upstream method.
- Update: when no review is running, run `git pull` in the checkout. Every link then shows the new files. No trigger runs this pull, and upstream adds none.
- Paired bundled plugins: `autoreview` (enabled), `crabbox` (enabled) and `beam` (enabled 11 November). The `beam` plugin receives uploaded sessions. The `beam` skill sends them.

## Archive

Arc moved these copies to the archive on the Gateway. It did not delete them.

- 11 November 2026: the five old agent-skills copies, to `~/.openclaw/archives/agent-skills-workspace-copies-2026-11-11`.
- 11 November 2026 (#1001): `openclaw-debugging`, `openclaw-pr-maintainer`, `openclaw-repair-sweep`, `openclaw-testing`, `openclaw-update`, `pr-simplify` and `test-audit`. These were frozen at OpenClaw `baccc7e`. All 41 file hashes match. For platform work, use a platform checkout after `git submodule update --init vendor/openclaw`.

## Open items

Each item needs an owner decision before Arc moves anything.

- `explainer`, `openclaw-managed-update` and both copies of `openclaw-google` have no current source owner.
- The extra directory points at retired Tools. Only `shared-coding-tools` still wins its name, and that skill is disabled. Removing the setting is a configuration change.
- `local-clawsweeper-review` stays held until the bot alignment work decides how ClawSweeper runs.
- Eleven active learned skills name retired repositories (openclaw-deploy, infrastructure, arc-forge-tools). `copy-openclaw-backups-offsite` still gives direct provider steps that differ from [OpenClaw maintenance](../../../docs/operations/openclaw-maintenance.md). The file and line evidence is in #1001.
- The 14 Cloudflare copies in `~/.agents/skills` have no recorded source.
