# Inactive admission record — upstream protected-main pattern

Related: platform#787. Source decision only. Not installation, activation, policy, or a grant.

Written against platform `1283773f` (origin/main on 10 November 2026). The earlier exact-P / zero-approvals design was not merged here. Do not revive it.

## Result

Immutable admission stays closed. `platform-plan-gate` still accepts only the existing plan, apply, and release-source modes. A string that looks like a private workflow, a protected-main ref, or an exact SHA is not a new identity. Unknown, omitted, ambiguous, or mismatched claims stay refusal. This file adds no runtime, CLI flag, policy, caller, workflow, permission, repository, or second engine.

## What this record replaces

The obsolete design treated a SHA-pinned organization ruleset workflow plus "required approvals stay zero" as the end state, and treated upstream's default-branch binding and code-owner recommendation as out of policy.

That framing is withdrawn:

- Zero required approvals was an emergency hold removal on 7 November 2026, not a principle. `AGENTS.md` and `tofu/github/main.tf` still describe that installed fact. This file does not change them and does not invent a second approver.
- Exact `sha` on `required_workflow` is not a blocker for the selected route. Upstream binds the trust-anchor workflow to protected `main` of a separate repository. The integrations/github 6.13.0 gap (ref present, separate sha absent) matters only for a later exact-SHA rule, which this tranche does not select.

## Selected pattern, and where it matches or leaves upstream

Match (public upstream practice, read 10 November 2026 in `claude-upstream-reviewer-process.md`; not copied into live settings here):

- Trust anchor is a **separate** workflow repository. Its protected `main` is what the organization required-workflow rule selects. Candidate workflow or import code in the target cannot report its own trust or choose that source.
- CODEOWNERS is **narrow**. Only trust paths request owner review. Agent review (autoreview, ClawSweeper, Codex) is advisory evidence, not an approval.
- An owner exception is a **written per-change record** (who directed it, exact head, advisory review, exact-head CI). It is not a blanket CI bypass. Required CI stays. Upstream bypass does not skip status checks.
- Publication is a **separate** authority (environment reviewer / one publication approval). Landing a source change does not publish.

Departure, on purpose:

- One human owner, not an upstream team. No machine reviewer is added. A second account that the same principal drives is not independent review.
- Platform does not adopt upstream's written "count 1, code owner, last push" as if owners waited for it. Public merges show owners often bypass that rule and write the exception down. This record requires the written exception. It does not pre-authorize bypass, and it does not require Samuel to approve ordinary non-trust-path changes.
- C and Q stay the candidate/qualification identity. P is the trust-anchor revision. **Main moving P does not move C or Q.** A P repair does not qualify a new candidate. Release-source remains read-only resolution (`effectAuthorized` false). It is not plan, qualification, publication, or effect authorization.
- No accepting OIDC route is designed here. Reusable-workflow examples are not this ruleset's claim tuple.

## Missing boundary (no workflow file is added)

A compact private "required plan" workflow is **not** vendored, not even as an inert template.

An honest inactive workflow would still name `id-token`, a runner, and a gate invocation. Those choices are the unobserved boundary:

1. The OIDC tuple of a ruleset-enforced run (`workflow_ref`, `workflow_sha`, any `job_workflow_*`, repository, ref, base) is not documented for this organization rule and has not been observed. Guessing it would be an accepting adapter.
2. Whether that run can mint an `id-token` for this gateway audience and land on the existing repository-level self-hosted runner is unproved.
3. Whether GitHub binds the rule result to workflow identity rather than a check name a candidate can copy is unproved.
4. Organization Administration write, a new private repository, and an organization Access share are outside this source change. Current repository App authority does not include them.

Until those are observed under separately admitted execution, with non-secret claim names only, the gate must not grow a route. Do not add a YAML file that pretends the boundary is known.

## Owners that stay closed

Reuse the existing gate. Do not copy it.

- `verify_token` — signature, issuer, audience, age, validity.
- Root policy files — no new policy in this tranche.
- `check_claims` — refuses a distinct reusable identity, requires `.github/workflows/plan.yml` in this repository, and requires the job ref to equal the workflow ref.
- `check_github` — the plan.yml blob at the workflow SHA must match protected `main`. Do not remove that comparison to fit a private workflow. Apply still requires current main head. Live run, attempt, job, and local runner binding stay.
- Release-source — frozen C=Q, independent P, protected history and tree. Policy text alone cannot assert them.

Existing callable modes must not accept a private-repo ref, a protected-main string, or a candidate-declared tooling SHA as a substitute for those checks.

## Not in this tranche

Narrow CODEOWNERS, `require_code_owner_review`, owner-exception wording in a ruleset, environments, check-owner replacement, and any ruleset apply are later `tofu/github` work. They are not authorized by this document.

Later effect admission still needs target locks, durable intent, replay and stale rejection, and target acceptance. Source admission must not emit a `platform-tofu` instruction.

## Proof already on this base

`python3 -I ansible/roles/gateway-runner/tests/test-plan-gate-release-source.py` owns the closed entrypoint: signed legacy plan/apply output, release-source with divergent frozen C while main and P move, missing bindings, incomplete tuples, unprotected history, workflow blob mismatch, bad signatures, and runner mismatch. It uses a local RSA key and synthetic read-only GitHub and root files. It does not prove GitHub token issuance, a live ruleset, or installed custody.

No new test is added. A foreign workflow path is already refused by `check_claims` (`the workflow is …, not <repo>/.github/workflows/plan.yml`). Another case would repeat that contract. There is no new accepting behavior to pin.
