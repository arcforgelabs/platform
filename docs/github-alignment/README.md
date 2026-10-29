# GitHub alignment with upstream OpenClaw

Samuel's goal (27 October 2026, platform#250): our GitHub org works in step
with the public upstream openclaw org, as close as is practical. That covers
bots, Actions, labels, issue and decision flows, and support run by OpenClaw
tools. The master build order (platform#215) still decides when a live change
happens. Plan page: [GitHub alignment](https://claude.ai/artifact/P47pdZwiomiXXqDugJoCsZ).

Upstream moves fast, so the target moves too. This folder is the living record.

| File | What it holds |
| --- | --- |
| [register.toml](register.toml) | One row per area: upstream, ours, status, score today and after the plan, phase, the reason a gap stays, the date we decided, and the re-check trigger. |
| [snapshot.json](snapshot.json) | The names upstream published when we last matched: workflows, path label rules, issue forms, PR sections, root AGENTS.md sections, code owner teams, bot app keys, bot names and ClawSweeper labels, with the upstream commits. |

## How it stays current

1. Each Monday `.github/workflows/upstream-watch.yml` clones the public
   upstream `.github` folder (no key) and compares it with `snapshot.json`.
2. For each set that changed it opens or updates one `Upstream drift: ...`
   issue. The issue names the register rows that follow that set.
3. For each row with a `recheck_by` date that has passed it opens a
   `Re-check due: ...` issue.
4. An agent answers the issue with one pull request. It either matches
   upstream, or keeps the gap and writes the reason, date and trigger in the
   register. Then it refreshes the snapshot:
   `scripts/github-alignment/upstream-watch --write-snapshot`.
   A choice that changes money or a goal goes to Samuel on a decision card.

Every pull request that touches this folder runs the unit tests and checks
that each register row has every field.

## Gap reasons

| Reason | Meaning |
| --- | --- |
| `none` | No barrier. We match it in the phase given. |
| `budget` | The upstream part is a paid product or paid compute. |
| `tokens` | The part calls a model for each item, so it costs per use. Model calls go through ClawRouter. |
| `scale` | The part pays off only with more people or more items than we have. |
| `order` | The part waits on a master build order step (platform#215). |

## Related files

- `.github/labels.json` and `.github/labeler.yml`: our labels and path label
  rules, in upstream's shape. Phase 1 applies them with `tofu/github`.
- `.github/workflows/workflow-lint.yml`: actionlint and zizmor, as upstream
  runs them.
- `.github/dependabot.yml`: weekly updates for pinned actions and providers.
