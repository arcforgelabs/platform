# AGENTS.md

Read `VISION.md` before starting work. `README.md` indexes the rest. The shared rules are referenced below; this repo's own rules are in Platform safeguards and Read when relevant, at the end.

<!-- arc-forge-org-consistency:start -->
Read the shared Arc Forge instructions before work:
https://github.com/arcforgelabs/tools/blob/main/docs/AGENTS.shared.md

Optional local source: ~/repos/tools/docs/AGENTS.shared.md.
Verify that the local checkout has the origin arcforgelabs/tools before use.
Do not copy the shared rules here.
Keep repository-specific safeguards and document references outside this block.

Common agent workflows: https://github.com/openclaw/agent-skills.
Product repositories own their product-specific skills.
Reusable release workflows: https://github.com/openclaw/release-workflows.
<!-- arc-forge-org-consistency:end -->

## Platform safeguards

- Privileged provider writes run only from prod-forge-gateway, through `platform-tofu` or the mint scripts, with a Deploy record (`docs/tracking.md`). Agents never hand-build a box or a setting.
- The gateway has no sudo password and no root shell. Operators run only `sudo -n platform-tofu plan|apply|destroy-target|new-state-key|list-outputs` and the installed mint scripts. Never ask Samuel for a sudo password: a step off that list goes in as code (a pull request, then a plain apply). His hand steps are a YubiKey sign-in or PIN, a Bitwarden unlock and a console click; ask for anything else only as the [decision framework](docs/decision-framework.md) says. Read [gateway access](docs/gateway-access.md) before you plan a gateway step.
- The dedicated certificate-only arc-operator has its own fixed sudo list and root device-pickup helper, not the ordinary operator list. Read docs/gateway-access.md and the operator acceptance runbook before use; no general shell, shared samuel runtime or raw approval-link logging. Explicit inventory revoke denies new sessions and removes its trust/sudo/dispatch; reconcile active jobs before it.
- A pull request cannot change `.github/workflows/plan.yml` and still get a gateway plan: the gateway plans only the workflow file on `main` (platform#56). CODEOWNERS routes review; it is not a mandatory approval gate. Samuel removed required GitHub approvals on 7 November 2026; keep the required CI and independent review.
- A new long-lived key adds its row to `docs/secrets/register.toml` in the same pull request.
- Never change ClickUp task statuses. Card rules are in `docs/work-cards.md`.

## Project skills

- **Issue and PR work:** [Platform PR maintainer](.agents/skills/platform-pr-maintainer/SKILL.md), a renamed copy of upstream `openclaw-pr-maintainer`.
- **Multi-item repair campaign, only on request:** [Platform repair sweep](.agents/skills/platform-repair-sweep/SKILL.md), a renamed copy of upstream `openclaw-repair-sweep`.
- **Simplify or audit tests:** unchanged upstream copies of [pr-simplify](.agents/skills/pr-simplify/SKILL.md) and [test-audit](.agents/skills/test-audit/SKILL.md).
- **Secret scanning alerts:** [Platform secret scanning maintainer](.agents/skills/platform-secret-scanning-maintainer/SKILL.md), a renamed copy of upstream `openclaw-secret-scanning-maintainer`.
- **Docs and agent instruction files:** unchanged upstream [technical-documentation](.agents/skills/technical-documentation/SKILL.md).
- **PR or issue agent transcripts, only on request:** unchanged upstream [agent-transcript](.agents/skills/agent-transcript/SKILL.md).
- Upstream skills keep their upstream names. Only a skill with an `openclaw-` name that points at OpenClaw-only files gets a `platform-` name.
- Claude Code finds these through `.claude/skills`, a link to `.agents/skills`.

## Read when relevant

- **New to platform work:** [agent handover](docs/handover/README.md) (draft) and its [dated state](docs/handover/state.md).
- **Recording work and deploys:** [tracking](docs/tracking.md).
- **Gateway steps and Samuel's hand steps:** [gateway access](docs/gateway-access.md).
- **Tests and proof:** [Platform Testing](.agents/skills/platform-testing/SKILL.md) selects checks; [proof standard](docs/proof-standard.md) records the principles (platform#262).
- **Work cards:** [work cards](docs/work-cards.md), read before you take or change a card.
- **Secrets:** [secret register](docs/secrets/README.md).
- **GitHub alignment with upstream:** [register](docs/github-alignment/README.md) (platform#250).
- **OpenTofu stacks:** each `tofu/<stack>/README.md`.
