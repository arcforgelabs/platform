---
name: arcforge-proof
description: "Select Platform proof for P28 and P30: focused local checks, broad PR CI, optional live gaps and required authenticated or external proof."
---

# Platform proof selection

Read [the proof standard](../../../docs/proof-standard.md), especially [P28 and P30](../../../docs/proof-standard.md#proof-routing-p28-and-p30).
It owns proof policy. This skill maps that policy to existing Platform entry points.
The repository maintainer workflow owns review, PR Evidence and delivery.
Do not use OpenClaw product commands as Platform commands.

## General skills

Discover and read unchanged `test-audit`, `pr-simplify` and `behavior-validator` through the OpenClaw harness.
Use `test-audit` for test authoring or audits.
Use `pr-simplify` before a PR or a large repair push.
Use `behavior-validator` for independent source-blind behavior proof against a prewritten contract.
Do not maintain copies or repeat their procedures here.
If discovery fails, record the missing package and ask the harness owner to repair it.
For missing packaged references, use the exact upstream source route in the [standard](../../../docs/proof-standard.md#source-owners).
Do not install a substitute or infer complete dependencies from a skill name.

## Platform proof

Select the changed contract and read its stack, role or script runbook before execution.
Inspect each test for dependencies, real effects, state and credential use.
A path that contains `test` does not establish safe execution.

| Changed contract | Focused proof and owning source | Boundary not proved |
| --- | --- | --- |
| Docs or skill routing | Check changed Markdown links, referenced entry points and `git diff --check`. Use a source-blind instruction trial for routing claims. | Installed discovery, future agent compliance or live activation. |
| OpenTofu stack | Use the stack README and its selected mock `tofu test` cases where present. Run relevant format and backend-free validation on qualified capacity. | Live provider behavior, state changes and deployment. |
| Role or gateway script | Use selected `ansible/roles/<role>/tests/` or `scripts/**/test-*` cases. Read the actual command in the [role CI](../../../.github/workflows/role-tests.yml). | Production identity, permissions, installation or external API acceptance. |
| Gateway plan or deployment claim | Use the [gateway-runner owner](../../../ansible/roles/gateway-runner/README.md) and [admitted gateway route](../../../docs/gateway-access.md). Record exact source and plan output. | A plan does not prove an apply or post-apply acceptance. |

These paths select existing proof; they are not commands to run every test.
The [GitHub alignment test](../../../scripts/github-alignment/test-upstream-watch) is an example of focused script proof.
The [gateway operator client test](../../../scripts/gateway/test-operator-client.py) is another existing entry point.
Do not run either merely because this skill names it.

## CI and required live proof

[plan.yml](../../../.github/workflows/plan.yml), [role-tests.yml](../../../.github/workflows/role-tests.yml) and other repository workflows own broad CI commands.
Read current required contexts from the [GitHub stack](../../../tofu/github/README.md) and actual PR checks.
Preserve `context`, `static`, `plan`, `role-test`, `box-policy` and `secret-scan` while those contexts remain required.
A skipped check is not a passed check.
Do not copy OpenClaw manual dispatch or draft-build commands into Platform.

Apply the proof standard distinction between optional live gaps and required live proof.
For a required external API, authenticated-risk or device claim, read the target runbook and record its exact acceptance gate.
If access or capacity is missing, keep that gate pending and limit the source claim.
Do not turn a fixture pass into live acceptance.

## Holds and activation

Keep untrusted code in admitted secretless isolation.
Keep the Crabbox test hold and all runtime gates in the [proof standard](../../../docs/proof-standard.md#isolation-holds-and-activation).
Never apply from a workstation or this chat Gateway.
A merged instruction change does not install a skill, change permissions or resume held tests.
Other repositories use their own proof commands and product runbooks.
