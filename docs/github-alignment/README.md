# GitHub alignment with upstream OpenClaw

Samuel's goal (27 October 2026, arcforgelabs/platform#250): our GitHub org works in step
with the public upstream openclaw org, as close as is practical. That covers
bots, Actions, labels, issue and decision flows, and support run by OpenClaw
tools. The master build order (arcforgelabs/platform#215) still decides when a live change
happens. Proposal page: [GitHub alignment](https://claude.ai/artifact/P47pdZwiomiXXqDugJoCsZ).

Upstream moves fast, so the target moves too. This README owns the current-versus-target summary.
The register owns each area's status, score, reason, date and re-check trigger.
Update both files when evidence changes. Do not add a second summary file.

| File | What it holds |
| --- | --- |
| [register.toml](register.toml) | One row per area: upstream, ours, status, score today and after the plan, phase, the reason a gap stays, the date we decided, and the re-check trigger. |
| [snapshot.json](snapshot.json) | The names upstream published when we last matched: workflows, path label rules, issue forms, PR sections, root AGENTS.md sections, code owner teams, bot app keys, bot names and ClawSweeper labels, with the upstream commits. |

## Current versus target

Checked on 29 October 2026 from `origin/main` at `4282925` and read-only GitHub requests.
The upstream target remains the 27 October snapshot, with source commits in `snapshot.json`.
A registered App does not prove that a bot runs in every repository.
A vendor review bot does not prove that a coding session uses its own author identity.

| Register area | Current state | Target and next proof |
| --- | --- | --- |
| `ids`, `agentdata` | Runner, alert receiver, ClawSweeper and vendor Apps exist. Local coding sessions still use Samuel's account. Arc has no named App. | Each harness and Arc act as themselves. Check the author of a real pull request. |
| `intake` | The 27 October survey found no issue webhook to work OpenClaw. Threads and ClickUp still carry work. | After Arc gets an identity, prove that a labelled issue starts an `arc/` branch and pull request. |
| `review` | ClawSweeper runs in part on field, flow and infrastructure. The survey found no coverage on platform, console, business or tools. | Prove ClawSweeper review in each remaining repository after identities work. |
| `stale`, `cmds` | Barnacle is installed on selected repositories. Its operation is unverified. The survey found no slash commands. | Prove stale-item actions and commands before wider rollout. |
| `forms`, `prt` | Platform and console have issue forms. Platform checks the four pull request sections. The title rule has no automated check. | Keep the forms current. Add the title check in separate work. |
| `wfsec`, `scan` | Platform runs actionlint, zizmor, Dependabot and a secret check. Public console has CodeQL configured. | Keep the existing checks. Record the private-platform CodeQL cost gap. Add opengrep in separate work. |
| `refresh` | The Monday workflow exists. Its pull request tests pass. No scheduled run exists yet. | Verify the first scheduled run. Add the requested testing files to the watch. |
| `docs` | The docs site has a test. Platform has no docs link check. | Add the link check in separate work. Docs agent and sync work remain later steps. |

The [register](register.toml) also owns the labels, rulesets, teams, proof bots,
runners and support gaps. Their phase gates remain in
[arcforgelabs/platform#215](https://github.com/arcforgelabs/platform/issues/215).

### Evidence and limits

- [The gap list](https://github.com/arcforgelabs/platform/issues/250#issuecomment-6443998784)
  records the bot coverage, missing identities, missing intake and proposed order on 27 October.
  Coverage outside the checks below remains dated survey evidence.
- [The identity decisions](https://github.com/arcforgelabs/platform/issues/250#issuecomment-6440030082)
  require a separate author identity for each harness. Later decisions keep
  [Grok and Codex on all repositories](https://github.com/arcforgelabs/platform/issues/250#issuecomment-6440053664).
- `gh api orgs/arcforgelabs/installations` confirms the named Apps on 29 October.
  This check reads App names and repository selection only. It does not read keys.
- `gh api user --jq .login` returns `IAMSamuelRodda` in this session.
  Recent [platform pull requests](https://github.com/arcforgelabs/platform/pulls)
  also show Samuel as the author of `cursor/`, `claude/` and `codex/` branches.
- Bot metadata confirms [ClawSweeper activity in field](https://github.com/arcforgelabs/field/pull/212#issuecomment-6443349004)
  and [infrastructure](https://github.com/arcforgelabs/infrastructure/pull/387#issuecomment-6148517958).
  Platform has [Codex vendor review activity](https://github.com/arcforgelabs/platform/pull/457#pullrequestreview-5697288839).
- The [console issue forms](https://github.com/arcforgelabs/console/tree/main/.github/ISSUE_TEMPLATE)
  exist. Its CodeQL default setup reports `configured` through
  `gh api repos/arcforgelabs/console/code-scanning/default-setup`.
- [Upstream watch checks](https://github.com/arcforgelabs/platform/actions/runs/40870224655)
  and [workflow lint](https://github.com/arcforgelabs/platform/actions/runs/40870224443) pass.
  `gh api 'repos/arcforgelabs/platform/actions/workflows/upstream-watch.yml/runs?event=schedule&per_page=1'`
  returns zero scheduled runs on 29 October.
- Local workflow files confirm the title, link and testing-watch gaps.
  This check does not test bot operation, issue delivery or provider settings.

### Scope and next steps

[arcforgelabs/platform#264](https://github.com/arcforgelabs/platform/pull/264) delivered the first phase 0 code.
This follow-up corrects the register and docs only. It does not finish arcforgelabs/platform#250.
Phase 0 still needs the title check, opengrep, docs link check and testing-watch additions.
Check whether platform has Python dependencies that need Dependabot before adding that ecosystem.

The issue's proposed order is identities, issue intake, wider ClawSweeper review, then helper bots.
Samuel must approve App creation. Live GitHub settings need his go and a Deploy record.
The two read-only ClawSweeper personal tokens stay until their replacement works.
Their deletion needs his go under
[arcforgelabs/platform#231](https://github.com/arcforgelabs/platform/issues/231).

This task makes no change to `tofu/github` or `.github/workflows/plan.yml`.
Ruleset work stays with arcforgelabs/platform#129. No apply or production action forms part of this task.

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
| `order` | The part waits on a master build order step (arcforgelabs/platform#215). |

## Related files

- `.github/labels.json` and `.github/labeler.yml`: our labels and path label
  rules, in upstream's shape. Platform labels are applied. The labeler workflow uses the path rules.
  Console labels remain open in the register.
- `.github/workflows/workflow-lint.yml`: actionlint and zizmor, as upstream
  runs them.
- `.github/dependabot.yml`: weekly updates for pinned actions and providers.
