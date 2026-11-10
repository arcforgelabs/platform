# Proof standard

How people and agents write and prove code in every Arc Forge repository. Samuel adopted it for all repositories on 27 October 2026 (platform#262). It follows upstream OpenClaw. When upstream changes these rules, this file changes too.

Study, numbers and sources: platform#262 and the page [How OpenClaw Tests Code](https://claude.ai/artifact/8xsGPAnGKLpqQgcZ6nQX52).

Which skill proves each rule: [`.agents/skills/arcforge-proof/SKILL.md`](../.agents/skills/arcforge-proof/SKILL.md). Upstream copies: `test-audit`, `pr-simplify`, `behavior-validator`.

## No ratio target, no coverage target

- Do not aim for a number of test lines per line of code. The ratio is a result, not a rule.
- Upstream OpenClaw reached 1.69 test lines per code line on 26 September 2026. Then it removed 1.33 million low-value test lines in one month, and the ratio fell to 1.24.
- Coverage is information only. It is not a gate. Coverage rewards duplicate tests.

## Rule 1: every test passes the value gate

Before you add or change a test, answer these four questions. The rule is the same for people and agents. The full gate is in [`.agents/skills/test-audit/SKILL.md`](../.agents/skills/test-audit/SKILL.md).

1. Which observable behaviour, invariant or independent contract does the test protect?
2. Which credible bug makes the test fail?
3. Why does no existing test prove it? Each contract has one owner test at the strongest boundary.
4. Does the test need an export, flag, wrapper or hook that no production code calls? If yes, move the proof to the real boundary.

Do not write these tests:

- Tests that compare a value with itself, or with a value that the code under test made.
- Tests that copy an inventory, a manifest or an export list.
- Tests that search source text, unless that is the cheapest guard of a user-facing contract.
- Tests that check how a function was called instead of what the user sees.
- Tests where a mock supplies the behaviour that the test asserts.
- A second test of a contract that another test already owns.

Keep tests for public interfaces, configuration, migration, storage, security, defaults and release contracts, even when they are slow or static.

## Rule 2: a fix is red, then green

- A fix brings one or two tests of the broken behaviour.
- The test fails on the base commit for the right reason. It passes with the fix.
- Put both runs in the pull request Evidence section.
- Write one owner test for each bug. Do not repeat the same bug at every layer it crosses.
- If you cannot run the test on the base commit, say so in Evidence.

## Rule 3: prove the real flow

Evidence shows the change in the real flow. Mocks and helper tests support this proof. They do not replace it.

| Repository | Owner test | Real-flow proof |
|---|---|---|
| platform (OpenTofu, Ansible, scripts) | `tofu test`, role tests, `scripts/**/test-*` | Plan output, or the gateway runner test |
| console | Worker tests and browser tests in Vitest | Screenshot or walkthrough with `VITE_DEMO=1`, desktop and phone width |

If the real flow cannot run, name the gap in Evidence.

## Rule 4: pull request checks are the broad proof

- Changed inputs select the affected owners, consumers and protected checks.
- Reused evidence stays valid only while the commit, configuration and dependencies stay unchanged.
- Cheap static guards run before a merge.
- Before a push, run only the tests for the code you changed, plus lint and format.
- The pull request checks run the broad suites.
- A failure is a defect. Fix it, or record it in the pull request with what you tried.
- Do not rerun a job only to get a green result.
- Do not hide a failure with retries, longer timeouts, weaker assertions or wider mocks.

## Rule 5: keep tests fast

- Each test file runs in less than 5 seconds.
- A test file that runs for more than 30 seconds needs a reason in the pull request: which contract it proves, and why no cheaper test can.
- Inject clocks. Do not use real timers, sleeps or polling.
- Measure each new or changed test file. Put its wall time in Evidence. When the pull request checks finish, add the check seconds too.
- A test that runs for seconds must prove a contract that no cheaper test can prove.
- When a suite becomes slow or full of duplicates, run a `test-audit` pass. Report the test lines before and after, and the production lines apart.

## Rule 6: long and live tests run before a release, not on each pull request

- Put long end-to-end tests, and tests that call live services, in a release-only tier.
- Pull request checks do not run the release-only tier.
- Keep one owner for each contract. Do not repeat a pull request test in the release tier.
- Today no repository has a release-only tier. Make one when the first long or live test arrives.

## Rule 7: never run outside code with secrets

- Code from an outside contributor or a fork never runs on a local machine, a gateway or a workstation.
- It runs only in pull request checks that have no secrets.
- A run that needs credentials needs Samuel's approval after review.
- Today only our own people and agents open pull requests. Console is public, so this rule applies from the first outside pull request.

## Who owns what

- This standard: how to write and prove code. Owner issue: platform#262.
- GitHub setup like upstream (bots, labels, rulesets, the weekly upstream watch): platform#250. The upstream watch also checks the upstream testing rules.
- Checks that stop an unsafe box (`box-policy`, `secret-scan`): platform#254.

## Upstream sources

- [`test-audit` skill](https://github.com/openclaw/openclaw/blob/main/.agents/skills/test-audit/SKILL.md), copied in `.agents/skills/test-audit/`.
- [`openclaw-testing` skill, proof policy](https://github.com/openclaw/openclaw/blob/main/.agents/skills/openclaw-testing/SKILL.md#proof-policy), and its source and state boundaries (Rule 7).
- [Writing and adding tests](https://github.com/openclaw/openclaw/blob/main/docs/help/testing/writing-tests.md), cost budget (Rules 5 and 6).
- Root `AGENTS.md`, "Untrusted contributor/fork code" (Rule 7).
- [Root `AGENTS.md`](https://github.com/openclaw/openclaw/blob/main/AGENTS.md): "Behavior over test count", "Prove it end to end", "Fixes prove the invariant", "PR CI = broad proof".
