# Proof standard

Platform records the Arc Forge test principles adopted in [#262](https://github.com/arcforgelabs/platform/issues/262).
Each repository owns its commands, required checks and activation runbooks.

## Platform testing

Use [Arc Forge Platform Testing](../.agents/skills/platform-testing/SKILL.md) for Platform work.
It follows the upstream `openclaw-testing` structure with necessary Platform substitutions.
It owns proof selection, source and state boundaries, and failure handling.
The repository maintainer workflow owns review, publication and protected landing.
Use the unchanged `openclaw-testing` skill for OpenClaw work.

## Test principles

- Use no test-line ratio or coverage target. Coverage is information, not proof of behavior.
- Protect observable behavior at its strongest owner boundary. Another layer must protect a distinct risk.
- Use independent expectations and synthetic data. Do not add test-only production hooks.
- Prove a repair against the original defect when feasible. Record unavailable base proof and its reason.
- Keep public interface, configuration, migration, storage, security and release contracts.
- Target less than five seconds per test file. Above thirty seconds, explain why no cheaper boundary proves the contract.
- Measure changed test-file wall time. Record the command, commit, result and available CI duration in Evidence.
- Long compositions need a named acceptance or release owner, without duplicate PR tests.
  This does not defer mandatory external API, authenticated or device acceptance.

Generic `test-audit`, `pr-simplify` and `behavior-validator` belong in the OpenClaw harness.
Discover and read them there when applicable. Do not maintain Platform copies.
If a packaged reference is absent, read its exact upstream revision.
Missing required source blocks only the affected procedure.

## Source and activation owners

- [OpenClaw Testing](https://github.com/openclaw/openclaw/blob/baccc7e152916c7f4a48596b5cb544c12264ac54/.agents/skills/openclaw-testing/SKILL.md).
- [Writing tests](https://github.com/openclaw/openclaw/blob/baccc7e152916c7f4a48596b5cb544c12264ac54/docs/help/testing/writing-tests.md).
- [GitHub alignment](github-alignment/README.md), [required checks #254](https://github.com/arcforgelabs/platform/issues/254) and [migration #950](https://github.com/arcforgelabs/platform/issues/950).

The Crabbox hold, secretless isolation, required checks and runtime safeguards remain in force.
A documentation merge does not install a skill or prove live acceptance.
[Operations owners](operations/README.md) and target runbooks retain deployment and recovery authority.
