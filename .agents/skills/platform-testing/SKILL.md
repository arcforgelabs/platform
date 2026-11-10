---
name: platform-testing
description: Choose proportional Arc Forge Platform tests/checks, diagnose failures, and route environment-sensitive or release proof to its owner.
---

# Arc Forge Platform Testing

Adapted from [OpenClaw Testing](https://github.com/openclaw/openclaw/blob/baccc7e152916c7f4a48596b5cb544c12264ac54/.agents/skills/openclaw-testing/SKILL.md).
This project skill retains its section and procedure structure with Platform-specific commands and safeguards.
Use the unchanged `openclaw-testing` skill for OpenClaw work.

## Proof policy

- **PR CI = default broad proof.** Complete focused checks, then publish the authorized PR.
  CI runs broad suites. Do not delay publication for a local full suite.
- **Build unavailable before publication:** record the exact missing check and capacity gap.
  Defer only checks that existing Platform CI can supply at the exact head.
  Require success before merge when the check is mandatory.
  This changes proof timing, not publication authority, trust, credentials or merge gates.
  Platform has no equivalent of OpenClaw’s manual `ci.yml` build command. Do not invent one.
- **Before PR, prove narrowly:** run selected existing tests for the changed contract, plus relevant lint and format checks.
  Prefer local proof for trusted, bounded work when dependencies, isolation and current host capacity are qualified.
  Local execution is optional. A focused command can still start a broad workload.
- **Choose remote proof deliberately.** Use PR CI for broad proof.
  Use another admitted target only for a named workload, with available capacity and task authority.
  Never force heavy work onto a busy machine or chain providers.
  Keep unavailable device, OS or live proof pending.
  The [Crabbox hold](https://github.com/arcforgelabs/platform/issues/699) remains in force until explicit test resumption.
  Do not allocate workers to satisfy this skill.
- **Never rerun or re-push just for green.** Fix real failures or record their exact evidence and uncertainty.
- Prove the changed contract, complete required gates, then finish.
  Broaden or repeat only for changed inputs, failures or a named unresolved risk.
- Follow scoped `AGENTS.md`. For test authoring or review, read the upstream
  [boundary guide](https://github.com/openclaw/openclaw/blob/baccc7e152916c7f4a48596b5cb544c12264ac54/docs/help/testing/writing-tests.md#prove-behavior-at-the-owning-boundary)
  and the unchanged harness `test-audit` skill.
  Discover generic skills through the harness. Do not keep repository copies.

## Select the proof

- Select proof for the touched contract. Reuse applicable evidence and report unrun checks.
  Prove user-visible behavior through its real entry point when safe and feasible.
  External APIs need live contract proof. An isolated fixture proves its local boundary, not provider acceptance.
- Runtime defect: reproduce the real entry point, then repeat it and relevant existing sibling checks.
- Trusted source: read the stack, role or script runbook and select its existing focused tests.
  Inspect dependencies, state, credentials and effects before execution. A test filename is not safety evidence.
- OpenTofu stack: select existing mock `tofu test` cases where supplied.
  Use relevant format and backend-free validation on qualified capacity.
  Stack READMEs own exact commands. Provider plans and applies use the admitted gateway route.
- Role or gateway script: select existing cases from `ansible/roles/<role>/tests/` or `scripts/**/test-*`.
  [Role CI](../../../.github/workflows/ci.yml) (`checks-roles` lane) records actual commands and dependencies.
  Synthetic success does not prove production identity, permissions or installation.
- Public interface or package contract: use representative consumers and required package proof, not an unrelated full sweep.
- Build output and package boundaries: use the repository build that covers the changed contract.
  Record uncovered packaging, platform or release requirements.
- Workflow: use `git diff --check` and the existing [workflow checks](../../../.github/workflows/workflow-sanity.yml).
- Docs only: relevant docs, link and format checks plus `git diff --check`. No runtime suite is required.
- Read on demand: the target stack README, [gateway access](../../../docs/gateway-access.md),
  [gateway runner](../../../ansible/roles/gateway-runner/README.md),
  [Plan workflow](../../../.github/workflows/plan.yml), [operations owners](../../../docs/operations/README.md)
  and [tracking](../../../docs/tracking.md).
- External API, authenticated-risk and native-device claims need their applicable live acceptance proof.
  Use the approved target, identity and runbook. A fixture cannot satisfy mandatory live proof.
  Record optional live gaps without overstating the source result.
  If required proof is unavailable, keep the affected stage blocked and name its owner.
  Do not merge when the task or runbook requires that proof before merge.
- Release proof: preserve source identities and exact results. Testing never grants release or deployment authority.

## Source and state boundaries

- Never execute untrusted contributor or fork code, wrappers or configuration on a local host, Gateway or workstation.
  Use an admitted secretless isolated route. Never hydrate an untrusted lease with credentials.
  Credentialed execution requires Samuel’s approval after review. Fork PRs cannot use Platform’s credentialed plan lane.
- Use isolated state and free ports. Preserve unrelated processes, live data and shared dependencies.
  Never restart, edit or test an operator Gateway without explicit task authority.
- Inspect concurrent commands for shared state and resource use. Run serially when isolation is uncertain.
  Platform has no Vitest cache or wrapper substitution for OpenClaw’s commands.
- Provider writes use [gateway access](../../../docs/gateway-access.md) and a [Deploy record](../../../docs/tracking.md#deploys).
  A source merge does not install skills, change permissions, resume held tests or prove live acceptance.

## CI failures

- Bind diagnosis to the exact head, run and job. Read existing failed logs before attributing a failure.
  Prefer actual job state over a stale PR summary.
- Use stock `octopool gh pr checks <pr> --repo arcforgelabs/platform --required` for required check state.
  Use stock `octopool gh run view <run> --repo arcforgelabs/platform --log-failed` for available failure logs.
  Platform has no `pnpm test:ci-failed` command.
- Distinguish product, test harness, infrastructure, credentials and superseded-run cancellation.
  Classify pre-existing, new or unknown failures from evidence, not matching job names alone.
- Fix new failures within task scope. Record an external owner when repair needs separate authority.
  Do not start unrelated test campaigns or credential changes.
- Never rerun jobs or push only to chase green. Never use a local full suite for CI repair.
- Preserve required `context`, `static`, `plan`, `role-test`, `box-policy` and `secret-scan` checks.
  Read current protection before landing. A skipped or failed required check is not success.
  [Platform landing](../../../docs/github-alignment/platform-landing.md) owns protected merge and uncertain-effect recovery.
  No inherited-CI exception is qualified for Platform. Do not copy OpenClaw’s bypass procedure.

### Baseline and expected-failure exceptions

Use narrow exceptions only when source evidence and task authority support each entry.
Record the reason in PR Evidence. Never mask a real regression or user-data change.
Blanket or unverified exceptions need approval.
Platform has no OpenClaw test-line allocation or baseline-pruning command. Do not create one by substitution.
Follow the unchanged harness `test-audit` and the upstream
[fixture contract](https://github.com/openclaw/openclaw/blob/baccc7e152916c7f4a48596b5cb544c12264ac54/docs/help/testing/fixtures.md#module-mocks-and-export-completeness)
when their procedures apply. Read missing packaged references at their recorded upstream revision.

### Test failure policy

- Failures are defects. Make a bounded reproduction attempt when safe and within scope.
  Identify the product, fixture, shared-state or ordering owner.
- For a proven repair, retain regression evidence or cite the responsible owner’s fix.
- If no safe repair is available, record the original failure, attempts, evidence and uncertainty.
  Continue independent work under normal CI and review gates.
- An unresolved failure does not create a new approval requirement by itself.
  It does not waive an enforced required check. A passing replay is not a proven repair.
- Never hide failures with retries, longer timeouts, weaker assertions, wider mocks or altered baselines.
