# Proof standard

Platform owns the Arc Forge proof principles adopted in [#262](https://github.com/arcforgelabs/platform/issues/262).
Each repository owns its commands, required CI and activation runbooks.
[arcforge-proof](../.agents/skills/arcforge-proof/SKILL.md) selects Platform proof.
The repository maintainer workflow owns review, publication and merge.

## Test value and regression proof

- Set no test-line ratio or coverage target. Coverage is information, not a substitute for behavior.
- Use the unchanged harness `test-audit` for new or changed tests and audit campaigns.
  Its [authoring gate](https://github.com/openclaw/openclaw/blob/baccc7e152916c7f4a48596b5cb544c12264ac54/.agents/skills/test-audit/SKILL.md#authoring-gate) owns the procedure.
- Protect observable behavior at its strongest owner boundary. Another layer must protect a distinct risk.
- Prove a fix on the base and repaired source. Record an unavailable base run and its reason.
- A failure must reach the intended contract, not fail during setup.
- Use independent expected results and synthetic data. Do not add test-only production hooks.
- Keep API, configuration, migration, storage, security and release contracts, even when static or slow.

## Proof routing: P28 and P30

| Proof class | Selection and completion condition |
| --- | --- |
| Focused local proof — P28 | Prefer a qualified, available host for trusted bounded work. Check dependencies, actual command workload, state isolation and capacity first. |
| Broad PR CI | Run the repository broad suites on the exact PR head. Preserve required checks and independent review. Local proof does not replace them. |
| Optional live gap — P30 | Prove the meaningful owner boundary. Record the missing live result and limit the claim. Optional live access alone need not delay source delivery. |
| Required live proof — P30 | Explicit live, external API and authenticated-risk proof remain required. Use the approved target, identity and runbook. A mock result cannot satisfy this requirement. |
| Unavailable required proof | Keep the affected acceptance or activation stage blocked. Record the missing route and next owner. Continue independent authorized source work. |

A short command can load a large compiler graph or start broad checks.
Local execution is not compulsory when the host or workload is unqualified.
Use existing PR CI for broad proof.
Select another admitted host only when the workload needs it and capacity is available.
Do not allocate a box by default, chain providers or force heavy work onto a busy host.
A missing command or credential is a gap, not permission to invent a tool or widen access.

External API changes need live contract proof.
Authenticated-risk claims need proof through the intended identity and access boundary.
Native-device claims need the applicable real-device proof.
An isolated fixture can prove a local boundary, not provider acceptance or live permissions.
A source PR may record pending live acceptance without claiming the integration works.
Do not merge when the task or owning runbook requires that proof before merge.
Never call the whole objective complete while required proof remains pending.

## Real-flow proof

Use the real entry point for the changed behavior when safe and feasible.
[arcforge-proof](../.agents/skills/arcforge-proof/SKILL.md#platform-proof) names the Platform entry points and limits.
Use the harness `behavior-validator` for an independent source-blind trial against a prewritten behavior contract.
Read its [upstream procedure](https://github.com/openclaw/agent-skills/blob/bca65a9ab72ee69af7e5a65370b65376f5db1b56/skills/behavior-validator/SKILL.md), not a maintained Platform copy.
Record source-blind trial limits separately from source review and live acceptance.
Other products retain their own proof guides; Platform does not prescribe their build commands.

## PR checks and proof reuse

- Changed inputs select the affected owners, consumers and protected checks.
- Reuse evidence only while its tested source, configuration, dependencies and environment remain applicable. Record the original commit.
- Cheap static guards run before a merge.
- Before publication, run focused checks for changed contracts, plus relevant lint and format checks.
- Docs-only changes need relevant docs, links and format checks, plus `git diff --check`. They need no runtime suite.
- PR CI supplies broad proof. Do not delay a PR for a local full suite.
- Record the exact commit, command, result, test wall time and available CI duration in Evidence.
- Classify failures by exact job and source. Fix new failures or record the defect, attempts and remaining uncertainty.
- Never rerun or push only to chase green. Never hide a failure with weaker assertions, wider mocks or altered timeouts.

The [upstream build deferral](https://github.com/openclaw/openclaw/blob/baccc7e152916c7f4a48596b5cb544c12264ac54/.agents/skills/openclaw-testing/SKILL.md#proof-policy) names OpenClaw-specific draft and manual CI commands.
It does not create a Platform draft-build route.
Use only commands and triggers that the actual target supports.
Missing required builds remain pending under the target workflow.

## Test cost and long checks

Target less than five seconds per test file.
Above thirty seconds, record the contract and why no cheaper boundary proves it.
Inject clocks instead of adding sleeps or real-time polling to tests.
Long end-to-end compositions belong in a named release or acceptance tier, without duplicate PR tests.
This cost rule does not defer explicitly required live, external API or authenticated-risk proof.
Keep each existing required check until its owner approves a source change.
The [upstream cost guide](https://github.com/openclaw/openclaw/blob/baccc7e152916c7f4a48596b5cb544c12264ac54/docs/help/testing/writing-tests.md#cost-budget) owns OpenClaw-specific commands and budgets.

## Isolation, holds and activation

Never execute untrusted contributor or fork code, wrappers or configuration on a local host, Gateway or workstation.
Use only an admitted secretless isolated route.
Platform fork PRs cannot enter the credentialed gateway plan lane.
A credentialed run needs Samuel’s approval after review; never hydrate an untrusted lease.

The Crabbox test hold remains in force until the [X Forge rebuild #699](https://github.com/arcforgelabs/platform/issues/699) and explicit test resumption.
Do not allocate workers or resume Crabbox tests to satisfy this standard.
Keep uncovered device, OS and heavy-test proof pending.

Use isolated state and synthetic data.
Do not restart, edit or test a real operator Gateway without explicit task authority.
Provider writes use the [gateway route](gateway-access.md) and a [Deploy record](tracking.md#deploys).
Source review, PR checks and merge do not activate installed skills or prove production acceptance.
[Operations owners](operations/README.md) and each target runbook retain activation and recovery gates.

## Source owners

Current upstream read: `openclaw/openclaw` at `baccc7e152916c7f4a48596b5cb544c12264ac54`, 10 November 2026.
The unchanged [openclaw-testing](https://github.com/openclaw/openclaw/blob/baccc7e152916c7f4a48596b5cb544c12264ac54/.agents/skills/openclaw-testing/SKILL.md) owns OpenClaw proof selection and source/state boundaries.
Do not rename its `pnpm`, `scripts/pr`, `ghx` or manual CI commands into fictional Platform tools.
General `test-audit` and `behavior-validator` packages belong in the OpenClaw harness.
Discover and read them there before use.
Discovery and matching bytes do not prove that packaged references resolve.
If a relative reference is absent, read that exact file from the recorded upstream revision.
Apply only commands that the actual product supports.
Missing discovery or required source blocks the affected procedure; it does not justify a repository copy.

Related owners: [GitHub alignment #250](github-alignment/README.md), [required checks #254](https://github.com/arcforgelabs/platform/issues/254), and [maintainer migration #950](https://github.com/arcforgelabs/platform/issues/950).
