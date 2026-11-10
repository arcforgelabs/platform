---
name: arcforge-proof
description: "Pick the proof for an Arc Forge change: which upstream skill to run, and the real-flow proof each repository needs in Evidence."
---

# Arc Forge proof

Use this when you write, change or review code or tests in an Arc Forge repository. The rules are in [`docs/proof-standard.md`](../../../docs/proof-standard.md). This skill only says which tool proves each rule here. Evidence format is in `platform-pr-maintainer`.

## Which skill

| When | Skill |
|---|---|
| You add or change a test | `test-audit`: answer the four-question gate |
| A suite is slow or full of duplicates | `test-audit` campaign |
| Before you open a pull request, or before a large repair push | `pr-simplify` |
| You claim that a user or operator flow works | `behavior-validator`, with a short behaviour contract |
| You write the pull request body | `platform-pr-maintainer` |

## Real-flow proof by repository

| Repository | Focused tests before push | Real-flow proof in Evidence |
|---|---|---|
| platform | `tofu test`, role tests, `scripts/**/test-*` for the changed code | The plan output, or the gateway runner test. Never apply from a workstation. |
| console | Worker and UI tests for the changed code, lint, format check, both builds | A screenshot or walkthrough with `VITE_DEMO=1`, at desktop and phone width. Synthetic data only. |

For a fix, put the test run on the base commit (red) and on the fix (green) in Evidence. Put the wall time of each new or changed test file in Evidence.

## Outside code

Code from an outside contributor or a fork never runs on a workstation, a gateway or any machine with keys. Use only pull request checks with no secrets. A credentialed run needs Samuel's approval after review.

## Upstream copies

`test-audit`, `pr-simplify` and `behavior-validator` are upstream copies. Each has an `UPSTREAM.md` with the source commit. Do not edit them here.
