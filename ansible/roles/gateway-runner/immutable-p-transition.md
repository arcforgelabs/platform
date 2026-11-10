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

Public sources, not an untracked local report:

- [release-workflows README at a3c83188](https://github.com/openclaw/release-workflows/blob/a3c83188f344414c993f6a5e4b43f16317ffc6f0/README.md) (ruleset workflows).
- [openclaw CODEOWNERS at bd634979](https://github.com/openclaw/openclaw/blob/bd63497962a1b90f2653ce1bdc350f31caaf4608/.github/CODEOWNERS).
- integrations/github 6.13.0 `required_workflows` schema: `repository_id`, `path`, `ref` default `master`, no separate `sha`.

Match:

- Trust anchor is a **separate** workflow repository. The organization required-workflow rule selects `refs/heads/main` there. That branch is trusted only after the private repository itself requires a pull request, narrow CODEOWNERS on the workflow path, and forbids deletion and force-push. Candidate workflow or import code in Platform cannot choose that source. Setting the selectors before that protection exists is not an allowed activation.
- CODEOWNERS, which is `.github/CODEOWNERS` and not a `tofu/github` resource, is **narrow** upstream. Agent review is advisory. Changing Platform's CODEOWNERS is its own later source change.
- An owner exception is a **written per-change record**. It is not authority to skip CI. Publication is a **separate** authority. Landing source does not publish.

Departure, including gaps the first draft called a match:

- **Privileged OIDC is not upstream's ruleset pattern.** Upstream's Crabbox ruleset workflow is credential-free on a GitHub-hosted runner. It does not ask a gateway to trust the OIDC identity of a ruleset run. Platform plan needs that trust because it reaches secrets. There is no upstream precedent for that private external workflow plus privileged gateway token. That gap stays open. The inactive ruleset in `tofu/github/organization.tf` does not close it.
- **Bypass and checks.** Upstream can keep required checks in a ruleset that has no bypass, or combine them with review rules. A bypass of a combined ruleset skips the rules in that ruleset, which can include status checks. OpenClaw's public layout separates those concerns; release-workflows has a combined ruleset. Platform `tofu/github/main.tf` combines `required_status_checks` and `pull_request` with OrganizationAdmin and repository-admin bypass. "Upstream bypass does not skip status checks" is **not** a verified upstream fact, and it is false for that Platform ruleset. Keeping CI outside any bypass is a later policy choice, not something this file claims is already true. This tranche adds no bypass actor on the new evaluate-only resource.
- One human owner, not an upstream team. No machine reviewer. This file does not pre-authorize a bypass.
- **Two uses of P.** Release-source `toolingSha` is a **Platform** commit: the gate requires `claims.sha == toolingSha` on Platform `main`. A trust anchor in another repository is a different P. Moving Platform main does not move C or Q, and it does not retarget that external P. Release-source does not already bind the external repository. Rebinding it is later work, after an observed tuple.
- No accepting OIDC route. Reusable-workflow examples are not this ruleset's claim tuple.

## Missing boundary (no workflow file is added)

A compact private "required plan" workflow is **not** vendored, not even as an inert template.

The workflow's home would be that private source repository, not Platform. A copy here would drift, and naming `id-token`, a runner label, or `platform-tofu plan` would be an input to a later request, not a fact about claims. It is still omitted: shipping it from Platform would pretend this repository owns it.

Unobserved, so the gate grows no route:

1. Which claim names carry the source repository, path, and SHA for a ruleset-enforced run.
2. Whether that run can mint an `id-token` for the gateway audience and use Platform's repository-level self-hosted runner. That is privileged gateway execution, separate from a credential-free probe.
3. Whether GitHub binds the rule result to workflow identity rather than a check name a candidate can copy.
4. Whether the ruleset job is visible at Platform's `actions/jobs/{check_run_id}` under a predictable name, and whether the event is `pull_request` or `merge_group`. `check_github` depends on the job lookup.
5. Organization Administration write, creating the private repository, an organization Access share, and that repository's own `main` ruleset: pull request, narrow CODEOWNERS on the workflow path, no deletion, no force-push. Current repository App authority does not include them. Do not set the Platform selectors, and do not treat that `main` as a trust anchor, until this protection is in reviewed source and applied.

A credential-free probe in the private repository could record items 1, 3, and 4 without the gateway. That probe is not this source change. Until a recorded tuple exists, do not guess claim names in policy or code.

## Owners that stay closed

Reuse the existing gate. Do not copy it.

- `verify_token` — signature, issuer, audience, age, validity.
- Root policy files — no new policy in this tranche.
- `check_claims` — refuses a distinct reusable identity, requires `.github/workflows/plan.yml` in this repository, and requires the job ref to equal the workflow ref.
- `check_github` — the plan.yml blob at the workflow SHA must match protected `main`. Do not remove that comparison to fit a private workflow. Apply still requires current main head. Live run, attempt, job, and local runner binding stay.
- Release-source — frozen C=Q, independent P, protected history and tree. Policy text alone cannot assert them.

Existing callable modes must not accept a private-repo ref, a protected-main string, or a candidate-declared tooling SHA as a substitute for those checks.

## Not in this tranche

Narrow `.github/CODEOWNERS`, `require_code_owner_review`, moving required checks out of the bypassable repository ruleset, environments, check-owner replacement, and applying either organization resource stay later. This document does not authorize them.

`tofu/github/organization.tf` now contains the inactive `platform_required_plan` resource at zero instances. See `tofu/github/README.md`. It is not activation.

Later effect admission still needs target locks, durable intent, replay and stale rejection, and target acceptance. Source admission must not emit a `platform-tofu` instruction.

## Proof already on this base

`python3 -I ansible/roles/gateway-runner/tests/test-plan-gate-release-source.py` owns the closed offline entrypoint: signed legacy plan/apply output, release-source with divergent frozen C while Platform main and Platform tooling P move, missing bindings, incomplete tuples, unprotected history, workflow blob mismatch, bad signatures, and runner mismatch. It uses a local RSA key and synthetic read-only GitHub and root files. It does not prove GitHub token issuance, a live ruleset, or installed custody.

No new gate test is added. A foreign workflow path is refused by `check_claims` (`path != repo/WORKFLOW`). The container fixture `tests/plan-gate-attack.sh` exercises that class of refusal; the offline file does not contain a separate other-repository case. The predicate is the same, so another offline case would not add a contract. The new organization ruleset is covered by `tofu/github/tests/organization.tftest.hcl`, which is not run by CI.
