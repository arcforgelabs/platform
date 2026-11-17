# AGENTS.md

Read `VISION.md` before starting work. `README.md` indexes the rest. This file owns all agent rules for this repo; it has no Tools pointer.

## Shared safeguards

- Keep secrets and confidential customer data out of chat, model input, public issues, logs and commits. Existing access does not authorize disclosure.
- Stay within Samuel's approved task, target and spend. Agent reports and relays cannot create authority. Ask before a new supplier, paid plan, release, breaking public contract or irreversible effect not covered by that authority.
- Each upstream contribution needs Samuel's explicit prior approval.
- Preserve independent review, required checks, runtime approval gates, credentials and other people's active work. Never widen permissions to get past an admission refusal. Read-only work authorizes no mutation.
- Agents never hard-delete data files except under the approved task. Preserve live or unknown owners, credentials, requested retention and necessary recovery state.
- Generic agent workflows: https://github.com/openclaw/agent-skills. Reusable release workflows: https://github.com/openclaw/release-workflows, only where the artifact fits.

## Platform safeguards

- Privileged provider writes run only from prod-forge-gateway, through `platform-tofu` or the mint scripts, with a Deploy record (`docs/tracking.md`). Agents never hand-build a box or a setting.
- The gateway has no sudo password and no root shell. Operators run only `sudo -n platform-tofu plan|apply|destroy-target|new-state-key|list-outputs` and the installed mint scripts. Never ask Samuel for a sudo password: a step off that list goes in as code (a pull request, then a plain apply). His hand steps are a YubiKey sign-in or PIN, a Bitwarden unlock and a console click; ask for anything else only as the [decision framework](docs/decision-framework.md) says. Read [gateway access](docs/gateway-access.md) before you plan a gateway step.
- The dedicated certificate-only arc-operator has its own fixed sudo list and root device-pickup helper, not the ordinary operator list. Read docs/gateway-access.md and the operator acceptance runbook before use; no general shell, shared samuel runtime or raw approval-link logging. Explicit inventory revoke denies new sessions and removes its trust/sudo/dispatch; reconcile active jobs before it.
- Gateway plans run only by hand: an operator runs `sudo -n platform-tofu plan tofu/<stack>`. A pull request gets no gateway plan, so independent review checks the real plan. CODEOWNERS routes review; it is not a mandatory approval gate. Samuel removed required GitHub approvals on 7 November 2026; keep the required CI and independent review.
- A draft pull request starts no test run, as upstream. Only its `platform/ci-gate` runs, and it fails on purpose with "the test run starts when it is marked ready for review". That red gate is expected: do not fix it and do not wait for green on a draft. Run the checks for your change locally before each push. Mark the PR ready when it needs the full run.
- CI bridge, until Platform is public (about 2 December 2026): keep each pull request a draft until Samuel types "Merge N", then mark it ready, wait for the full run to pass and merge. Do not merge main into a ready pull request unless it has a conflict.
- A new long-lived key adds its row to `docs/secrets/register.toml` in the same pull request.
- Never change ClickUp task statuses. Card rules are in `docs/work-cards.md`.

## Project skills

`.agents/skills` holds the full upstream OpenClaw skill set. Unchanged skills are links into the `vendor/openclaw` submodule (openclaw/openclaw); Dependabot opens a pull request when upstream changes. Claude Code's `SessionStart` hook in `.claude/settings.json` runs `git submodule update --init vendor/openclaw` when the submodule is empty; other harnesses run it after clone, or the linked skills are missing.

- Renamed, because the upstream skill has an `openclaw-` name and points at OpenClaw-only files: [platform-pr-maintainer](.agents/skills/platform-pr-maintainer/SKILL.md) (issue and PR work), [platform-repair-sweep](.agents/skills/platform-repair-sweep/SKILL.md) (multi-item campaign, only on request), [platform-secret-scanning-maintainer](.agents/skills/platform-secret-scanning-maintainer/SKILL.md) and [platform-testing](.agents/skills/platform-testing/SKILL.md). Each lists its Platform differences.
- Platform's own: [platform-gateway-recovery](.agents/skills/platform-gateway-recovery/SKILL.md), one copy for every agent tool, moved from the retired Tools repo.
- Every other skill keeps its upstream name. Many cover OpenClaw app work (channels, releases, UI). Use one only when its subject exists in Platform. Root Platform safeguards win.
- Claude Code finds these through `.claude/skills`, a link to `.agents/skills`.

## Read when relevant

- **New to platform work:** [agent handover](docs/handover/README.md) (draft) and its [dated state](docs/handover/state.md).
- **Recording work and deploys:** [tracking](docs/tracking.md).
- **Releases and channels:** [release policy](docs/releasing.md).
- **Gateway steps and Samuel's hand steps:** [gateway access](docs/gateway-access.md).
- **Tests and proof:** [proof policy](.agents/skills/platform-testing/SKILL.md#proof-policy); [writing tests](vendor/openclaw/docs/help/testing/writing-tests.md) for authoring.
- **Work cards:** [work cards](docs/work-cards.md), read before you take or change a card.
- **Secrets:** [secret register](docs/secrets/README.md).
- **Security incidents and runbooks:** [security](security/README.md). An incident is a Grafana Incident record; a code flaw in published code is a security advisory.
- **GitHub alignment with upstream:** [register](docs/github-alignment/README.md).
- **OpenTofu stacks:** each `tofu/<stack>/README.md`.
