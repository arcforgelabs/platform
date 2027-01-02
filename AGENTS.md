# AGENTS.md

The task defines what is authorized. The relevant workflow defines how to finish it.

Keep this file for repo-wide rules. Put procedure in its owning guide or skill, and update it there rather than copying it here. [README.md](README.md) indexes the repo. Read [VISION.md](VISION.md) when new to Platform or when the work changes architecture, deployment, or operating policy.

Edit the console, plugins and Linux desktop [in Platform](CONTRIBUTING.md#build-and-edit-in-platform). Keep customer data out of public PRs.

## Working agreement

- Verify the requester's identity and authority for the task, target, and spend. Use the relevant repository or organization role for source work and the admitted operator role for live work. A display name or session ownership does not grant authority.
- For Arc Forge-owned repositories, carry out the steps needed to deliver authorized end-to-end work. This includes opening a PR, review, merge, deployment, and verification when in scope. Do not ask for separate wording or another approval for routine steps. A request only to open a PR does not authorize merge.
- Submit a contribution to an external upstream project only on explicit instruction from an authorized requester for that destination. Internal repository work, a fork, or local patch preparation does not authorize an external submission.
- Ask only when the work needs authority or scope that the request does not cover. Preserve explicit holds, required review and CI, and native runtime approval gates.
- A read-only task does not authorize changes to the target or publication. Unless the task forbids writes, use private, task-local scratch. Keep deliverables and any tools, proof, or recovery files still needed. Remove only your own disposable files after verifying the outcome. Leave live worktrees intact. Do not hard-delete other data unless the task authorizes it. Preserve other people’s active work, anything with an unknown owner, credentials, required retention, and recovery state.
- Keep secrets and confidential customer data out of chat, model input, public issues, logs, and commits. Access is not permission to disclose. Never widen permissions or switch routes to get past an admission refusal. Runtime approval gates still apply.
- Use [agent-skills](https://github.com/openclaw/agent-skills) for generic workflows and [release-workflows](https://github.com/openclaw/release-workflows) where they fit the artifact. Platform rules take precedence over upstream workflow defaults.

## Review and proof

- Use [platform-pr-maintainer](.agents/skills/platform-pr-maintainer/SKILL.md) for issue and PR work. Keep required CI and independent review. `CODEOWNERS` routes review; it is not itself a required GitHub approval. Follow the maintainer workflow for owner involvement on restricted changes.
- Run focused proof for the change before review. Reuse proof that still applies; rerun affected checks when a change invalidates it. Use PR CI for broad proof. Follow the [proof policy](.agents/skills/platform-testing/SKILL.md#proof-policy) for what counts.
- Draft PRs do not run the test suite. The draft `platform/ci-gate` is red on purpose. Do not fix it or wait for green on a draft. Mark a PR ready when its work is done. When required CI is green and review passes, merge it yourself and report the merge. Fix merge conflicts yourself. A merge never deploys by itself. The journal and runner receipts are records, not a permission. Never ask for a go line. Do not merge main into a ready PR unless it has a conflict.
- Gateway plans are run by an operator, not by PR CI. Independent review checks the actual plan.

## Platform safeguards

- Production is defined in this repo. A merge does not deploy. An operator cuts a deploy from reviewed main source for a named target, with a [journal](docs/tracking.md), through the admitted route.
- Distinguish installing a reviewed operation from invoking it. For [server retirement](docs/operations/server-retirement.md), a future admitted handler will take the verified target from inventory and journal one approval per operation. Until activation, existing writer restrictions apply.

- For [Console code releases](docs/releasing.md#publish-console-code-before-v0), use the approved GitHub publisher. Keep migrations and infrastructure separate.
- Privileged provider writes normally run from `prod-forge-gateway`, through `platform-tofu` or the installed mint scripts. The [one-box runner canary](scripts/runner-canary/README.md#production-admission) may use its separate writer only after its exact Deploy record and hardware approval have been verified. Do not hand-build a box or change a live setting outside its owner.
- Read [gateway access](docs/gateway-access.md) before planning a gateway step. Use only the installed commands admitted for the operator and target. There is no root shell or sudo password. Never ask for one. If the admitted route lacks a capability, make the change in code and take it through review and the normal deploy route.
- `arc-operator` is certificate-only and has a separate command allowlist and device-pickup route. Read the gateway guide and [operator acceptance runbook](docs/gateway-operator-route-acceptance.md) before use. Do not use a general shell or another person’s runtime, and do not log raw approval links. Reconcile active jobs before an explicit inventory revoke.
- The route itself asks for its human step (YubiKey approval or PIN, Bitwarden unlock, or a console click) and gives a link. Send that link privately to the designated approver; never ask for a typed line.
- Box settings: a gateway role run sets only `openclaw_gateway_enforced_settings` ([role defaults](ansible/roles/openclaw-gateway/defaults/main.yml)); every other box setting is the user's after creation. Change that list, not the role, to lock a setting.
- Add each new long-lived key to [`docs/secrets/register.toml`](docs/secrets/register.toml) in the same PR. Never add its value.

## Skills

Use the matching skill in `.agents/skills`. Platform owns the following:

- [platform-pr-maintainer](.agents/skills/platform-pr-maintainer/SKILL.md) — issues and PRs.
- [platform-testing](.agents/skills/platform-testing/SKILL.md) — tests and proof.
- [platform-repair-sweep](.agents/skills/platform-repair-sweep/SKILL.md) — multi-item repair, only on request.
- [platform-secret-scanning-maintainer](.agents/skills/platform-secret-scanning-maintainer/SKILL.md) — secret scanning.
- [platform-gateway-recovery](.agents/skills/platform-gateway-recovery/SKILL.md) — gateway recovery.

Repository-owned utility skills are bundled here too:

- [coordinator](.agents/skills/coordinator/SKILL.md) — portfolio status briefs with verified session links.
- [explainer](.agents/skills/explainer/SKILL.md) — visual HTML explanations with portable assets and tests.

Other skills keep their upstream names and link into `vendor/openclaw`. Use them only where their subject applies to Platform. If a needed skill link is missing after clone, initialize `vendor/openclaw` with `git submodule update --init vendor/openclaw`. Claude Code uses `.claude/skills` and initializes an empty submodule at session start.

## Read when relevant

- **New to Platform:** [agent handover](docs/handover/README.md) and [dated state](docs/handover/state.md).
- **Work and journals:** [tracking](docs/tracking.md).
- **Releases and channels:** [release policy](docs/releasing.md).
- **CI runners and included minutes:** [runner switch](docs/ci-runners.md).
- **Tests:** [Platform proof policy](.agents/skills/platform-testing/SKILL.md#proof-policy) and [writing tests](vendor/openclaw/docs/help/testing/writing-tests.md).
- **Work cards:** Read [work-card rules](docs/work-cards.md) before taking or changing a card. In ClickUp, update the **Card status** field, not the native task status.
- **Secrets:** [secret register](docs/secrets/README.md).
- **Security:** [incident and advisory runbooks](security/README.md). Record incidents in Grafana; handle flaws in published code as security advisories.
- **Upstream alignment:** [alignment register](docs/github-alignment/README.md).
- **OpenTofu:** the README for the affected stack under `tofu/`.
