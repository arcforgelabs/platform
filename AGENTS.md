# AGENTS.md

The task defines what is authorized. The relevant workflow defines how to finish it.

Keep this file for repo-wide rules. Put procedure in its owning guide or skill, and update it there rather than copying it here. [README.md](README.md) indexes the repo. Read [VISION.md](VISION.md) when new to Platform or when the work changes architecture, deployment, or operating policy.

## Working agreement

- Continue within Samuel’s approved task, target, and spend. Make routine, reversible choices without asking. Carry existing authority through review, fixes, retries, recovery, and cleanup. A restart or handoff is not a reason to ask again.
- Ask before adding an effect the task does not cover: a new target, supplier, cost, release, breaking public contract, or irreversible change. Pause only that step and keep doing the authorized work. Follow the [decision framework](docs/decision-framework.md). An agent report or relay is not itself authority; a relay can point to verified human authorization.
- Local investigation and patch preparation do not authorize publication. Publish upstream only when Samuel has explicitly authorized that scope. A request to open a named upstream PR already supplies that approval; revisions and routine follow-through within the same scope do not need another ask.
- A read-only task does not authorize changes to the target or publication. Unless the task forbids writes, use private, task-local scratch. Keep deliverables and any tools, proof, or recovery files still needed. Remove only your own disposable files after verifying the outcome. Leave live worktrees intact. Do not hard-delete other data unless the task authorizes it. Preserve other people’s active work, anything with an unknown owner, credentials, required retention, and recovery state.
- Keep secrets and confidential customer data out of chat, model input, public issues, logs, and commits. Access is not permission to disclose. Never widen permissions or switch routes to get past an admission refusal. Runtime approval gates still apply.
- Use [agent-skills](https://github.com/openclaw/agent-skills) for generic workflows and [release-workflows](https://github.com/openclaw/release-workflows) where they fit the artifact. Platform rules take precedence over upstream workflow defaults.

## Review and proof

- Use [platform-pr-maintainer](.agents/skills/platform-pr-maintainer/SKILL.md) for issue and PR work. Keep required CI and independent review. `CODEOWNERS` routes review; it is not itself a required GitHub approval. Follow the maintainer workflow for owner involvement on restricted changes.
- Run focused proof for the change before review. Reuse proof that still applies; rerun affected checks when a change invalidates it. Use PR CI for broad proof. Follow the [proof policy](.agents/skills/platform-testing/SKILL.md#proof-policy) for what counts.
- Draft PRs do not run the test suite. The draft `platform/ci-gate` is red on purpose. Do not fix it or wait for green on a draft. Mark a PR ready when its work is done. When required CI is green and review passes, merge it yourself and report the merge. Fix merge conflicts yourself. A merge never deploys by itself. Samuel's instruction that names a target covers code, deploy and verify for that target ([decision framework](docs/decision-framework.md)); continue under it and do not ask again. The journal and runner receipts record target, source, result and verification; they are records, not a new permission. Never ask for a go line. Ask only for the device approval a gateway sitting needs, and for effects outside the scope (a new target, cost, supplier or delete). Do not merge main into a ready PR unless it has a conflict.
- Gateway plans are run by an operator, not by PR CI. Independent review checks the actual plan.

## Platform safeguards

- Production is defined in this repo. A merge does not deploy. An operator cuts a deploy from reviewed main source for a named target, with a [journal](docs/tracking.md), through the admitted gateway route.
- Privileged provider writes run only from `prod-forge-gateway`, through `platform-tofu` or the installed mint scripts. Do not hand-build a box or change a live setting outside its owner.
- Read [gateway access](docs/gateway-access.md) before planning a gateway step. Use only the installed commands admitted for the operator and target. There is no root shell or sudo password. Never ask for one. If the admitted route lacks a capability, make the change in code and take it through review and the normal deploy route.
- `arc-operator` is certificate-only and has a separate command allowlist and device-pickup route. Read the gateway guide and [operator acceptance runbook](docs/gateway-operator-route-acceptance.md) before use. Do not use a general shell or Samuel’s runtime, and do not log raw approval links. Reconcile active jobs before an explicit inventory revoke.
- Ask Samuel for the human step the route requires: YubiKey sign-in or PIN, Bitwarden unlock, or a console click. Use the decision framework for anything beyond those steps.
- Add each new long-lived key to [`docs/secrets/register.toml`](docs/secrets/register.toml) in the same PR. Never add its value.

## Skills

Use the matching skill in `.agents/skills`. Platform owns the following:

- [platform-pr-maintainer](.agents/skills/platform-pr-maintainer/SKILL.md) — issues and PRs.
- [platform-testing](.agents/skills/platform-testing/SKILL.md) — tests and proof.
- [platform-repair-sweep](.agents/skills/platform-repair-sweep/SKILL.md) — multi-item repair, only on request.
- [platform-secret-scanning-maintainer](.agents/skills/platform-secret-scanning-maintainer/SKILL.md) — secret scanning.
- [platform-gateway-recovery](.agents/skills/platform-gateway-recovery/SKILL.md) — gateway recovery.

Other skills keep their upstream names and link into `vendor/openclaw`. Use them only where their subject applies to Platform. If a needed skill link is missing after clone, initialize `vendor/openclaw` with `git submodule update --init vendor/openclaw`. Claude Code uses `.claude/skills` and initializes an empty submodule at session start.

## Read when relevant

- **New to Platform:** [agent handover](docs/handover/README.md) and [dated state](docs/handover/state.md).
- **Work and deploy records:** [tracking](docs/tracking.md).
- **Releases and channels:** [release policy](docs/releasing.md).
- **Tests:** [Platform proof policy](.agents/skills/platform-testing/SKILL.md#proof-policy) and [writing tests](vendor/openclaw/docs/help/testing/writing-tests.md).
- **Work cards:** Read [work-card rules](docs/work-cards.md) before taking or changing a card. In ClickUp, update the **Card status** field, not the native task status.
- **Secrets:** [secret register](docs/secrets/README.md).
- **Security:** [incident and advisory runbooks](security/README.md). Record incidents in Grafana; handle flaws in published code as security advisories.
- **Upstream alignment:** [alignment register](docs/github-alignment/README.md).
- **OpenTofu:** the README for the affected stack under `tofu/`.
