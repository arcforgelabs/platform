# AGENTS.md

Read `VISION.md` before work. `README.md` indexes the project. This file owns Platform project instructions.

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

## Project workflows

Read the repository-local [Platform PR maintainer](.agents/skills/platform-pr-maintainer/SKILL.md) for issue and PR work.
Use the [Platform repair sweep](.agents/skills/platform-repair-sweep/SKILL.md) only for an authorized multi-item campaign.
Read the [review route](docs/reference/pull-request-review-flow.md) before code publication.
The [49-choice map](docs/github-alignment/maintainer-adoption.json) records exact upstream and local owners.
These project owners replace the generic Tools maintainer selector for Platform.
Shared organizational safeguards still apply.
These entries reference pinned upstream sources; they do not fork those workflow bodies.
Generic coding skills belong in the OpenClaw harness, not a global copy of these project procedures.
The original Arc-only repair, cleanup and CI exceptions do not extend to other agents.
Required checks, independent review, runtime gates and explicit holds remain unchanged.

## Adopted project principles

<a id="p01"></a>
- **P01 — Task authority.** The task defines scope and authorization. The selected workflow owns execution, publication, recovery and cleanup.

<a id="p02"></a>
- **P02 — User instruction precedence.** Explicit user instructions override workflow defaults. Host limits and required authorization boundaries still apply.

<a id="p12"></a>
- **P12 — New effects beyond bug fix.** Ask before new configuration options, breaking public contracts, paid services or destructive actions outside the approved task. Intentional schema, durability, retention or permission changes beyond a bug fix need authority.

<a id="p13"></a>
- **P13 — Release and dependencies.** Fix or ship authority is not release authority. Protocol bumps, dependency patches, overrides and vendoring need explicit approval.

<a id="p14"></a>
- **P14 — Gateway/live state.** Changes or restarts to a Gateway or live state not created by the task need task-specific approval. Use the admitted deployment owner.

<a id="p15"></a>
- **P15 — Current authority.** Security effects need current owner-held authority. Revalidate after awaited work and immediately before the effect. A matching token alone does not prove authority.

<a id="p16"></a>
- **P16 — Least restrictive safeguard.** Use the least restrictive effective safeguard. Weigh concrete risk against effort, lockouts and lost capability. Do not invent extra gates.

<a id="p27"></a>
- **P27 — Finish without optional proof.** When behavior is proven and required gates pass, finish the authorized delivery. Optional proof and speculative cleanup do not delay completion.

<a id="p29"></a>
- **P29 — Untrusted code.** Run untrusted contributor or fork code only in secretless isolation. Do not run it on a credentialed Gateway or workstation. Preserve explicit test holds.

<a id="p31"></a>
- **P31 — Freshness.** Do not rebase or merge main merely because it advanced. Refresh for conflicts, a named failed guard, an explicit request or material base risk.

<a id="p35"></a>
- **P35 — Preparation before approval.** Complete authorized preparation before a new approval gate. Present the concrete result and pause only the gated effect.

<a id="p44"></a>
- **P44 — Failure stop rule.** After two identical tooling failures without new evidence, or ten minutes without progress, select an authorized supported alternative. Reconcile uncertain writes first. Never bypass a guard.

<a id="p45"></a>
- **P45 — Tool swaps.** Tool substitutions need approval. The approved Platform mapping uses stock Octopool and existing project owners. It needs no repeated routine consent and grants no new capability.


## Platform safeguards

- Privileged provider writes run only from prod-forge-gateway, through `platform-tofu` or the mint scripts, with a Deploy record (`docs/tracking.md`). Agents never hand-build a box or a setting.
- The gateway has no sudo password and no root shell. Operators run only `sudo -n platform-tofu plan|apply|destroy-target|new-state-key|list-outputs` and the installed mint scripts. Never ask Samuel for a sudo password: a step off that list goes in as code (a pull request, then a plain apply). His hand steps are a YubiKey sign-in or PIN, a Bitwarden unlock and a console click; ask for anything else only as the [decision framework](docs/decision-framework.md) says. Read [gateway access](docs/gateway-access.md) before you plan a gateway step.
- The dedicated certificate-only arc-operator has its own fixed sudo list and root device-pickup helper, not the ordinary operator list. Read docs/gateway-access.md and the operator acceptance runbook before use; no general shell, shared samuel runtime or raw approval-link logging. Explicit inventory revoke denies new sessions and removes its trust/sudo/dispatch; reconcile active jobs before it.
- A pull request cannot change `.github/workflows/plan.yml` and still get a gateway plan: the gateway plans only the workflow file on `main` (platform#56). CODEOWNERS routes review; it is not a mandatory approval gate. Samuel removed required GitHub approvals on 7 November 2026; keep the required CI and independent review.
- A new long-lived key adds its row to `docs/secrets/register.toml` in the same pull request.
- Never change ClickUp task statuses. Card rules are in `docs/work-cards.md`.

## Read when relevant

- **New to platform work:** [agent handover](docs/handover/README.md) (draft) and its [dated state](docs/handover/state.md).
- **Recording work and deploys:** [tracking](docs/tracking.md).
- **Gateway steps and Samuel's hand steps:** [gateway access](docs/gateway-access.md).
- **Tests and proof:** [Platform Testing](.agents/skills/platform-testing/SKILL.md) selects checks; [proof standard](docs/proof-standard.md) records the principles (platform#262).
- **Work cards:** [work cards](docs/work-cards.md), read before you take or change a card.
- **Secrets:** [secret register](docs/secrets/README.md).
- **GitHub alignment with upstream:** [register](docs/github-alignment/README.md) (platform#250).
- **OpenTofu stacks:** each `tofu/<stack>/README.md`.
