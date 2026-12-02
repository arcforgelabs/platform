# Publication and native landing

- Scoped publication/landing authority only. Root approval, source-trust, contributor-credit, exact-head gates remain. Ordinary ship ≠ release publication.

## Checkout and source

- Reuse the assigned task checkout if its physical path is within the allowed read/write scope. Check the repository, remote, worktree status, and PR base and head before editing. Preserve unrelated changes and live worktrees.
- Run the Platform wrapper from trusted source, never from the PR under review. The implementation follows OpenClaw's `workspace` → `review-init` → `prepare-run` → `merge-run` sequence. It binds the local detached review worktree and evidence to Git objects and uses Platform's existing protected Octopool client for GitHub. The maintainer inspects the diff separately; the wrapper does not review or execute contributor code. It does not provision dependencies, rewrite or push the head, or use upstream product gates. The vendor pin is [`5fecd066`](https://github.com/openclaw/openclaw/blob/5fecd066ad5fd78ffe3a38cf25cc2cae73e71f21/scripts/pr); upstream main at [`92d147da`](https://github.com/openclaw/openclaw/blob/92d147da1552602f7636665e49dd75677b5e48d3/scripts/pr) still binds its wrapper to OpenClaw and adds recovery routes outside Platform's ordinary immediate squash scope.

  ```sh
  scripts/pr workspace "$PR"
  scripts/pr review-init "$PR"
  scripts/pr prepare-run "$PR" --expected-head "$REVIEWED_HEAD" --review-evidence "$REVIEW_JSON"
  scripts/pr merge-run "$PR" --expected-head "$REVIEWED_HEAD" \
    --subject "$INSPECTED_SUBJECT" --body-file "$ABSOLUTE_BODY_FILE"
  ```

  Check the physical preflight paths against tool scope before init. Review-init provisions a detached, unpopulated worktree; inspect the trusted Git object range with `git diff --no-ext-diff --no-textconv "$MERGE_BASE" "$REVIEWED_HEAD"` from the trusted checkout. Do not run contributor files. Save a structured independent review JSON with the exact `reviewedHead`, `mergeBase`, `reviewer`, `reviewedAt`, `verdict: "approve"`, `summary`, and `findings`; prepare-run checks the binding and rejects the PR author as reviewer. This receipt records the review, but does not establish that its author actually performed it. Use only the operator-admitted Octopool client and writer. Before creating the merge intent, merge-run requires a protected (no local fallback) identity read and confirms the writer has Platform push/maintain/admin capability; an unavailable or underprivileged writer stops before intent creation. If dispatch is uncertain, keep the merge intent in the shared repository Git-directory artifact directory and reconcile with fresh GitHub state before any retry; do not clone around it. After merge, verify main ancestry, landed content and main CI through the [Platform landing runbook](../../../../docs/github-alignment/platform-landing.md#ordinary-protected-landing).
- If the head changes, rerun `review-init`. It advances only a worktree it created that contains just `.git` and has no index or lock. An empty index can represent staged deletions. If the worktree is unmarked or not pristine, preserve it and the receipts for the checkout owner to inspect. A separate trusted checkout can initialize a fresh review without changing the old worktree.

  Treat the wrapper-created worktree as read-only. Git's worktree lock is a hold marker, not a mutex for HEAD updates. To place a hold that cannot race a wrapper refresh, use the same per-PR lock that the wrapper uses (substitute the absolute paths returned by `workspace`; the artifact directory must already exist):

  ```sh
  flock -x "$ARTIFACT_DIRECTORY/lock" git worktree lock "$REVIEW_WORKTREE"
  ```
- Do not execute untrusted PR code locally or relax access controls when a tool or credential is unavailable. Follow the owning proof policy for an isolated test route.
- For missing history, deepen the existing clone rather than making a fresh full clone. Keep `blob:none`; use the [history recovery recipe](https://github.com/openclaw/openclaw/blob/5fecd066ad5fd78ffe3a38cf25cc2cae73e71f21/docs/reference/scripts/pr-tooling.md#reuse-the-base-and-fetch-only-needed-history). Managed shallow bases use their Doctor/lifecycle owner; task-owned ordinary clones can deepen just the needed refs. Diagnose a failed unshallow in place; do not clone again or remove the filter.

## Open or update the PR

- Current template + real body file; preserve human credit, maintainer-editable branches when safe. Fork edits: heed Actions/secrets warning.
- Follow the [proof policy](../../platform-testing/SKILL.md#proof-policy), including its draft/CI route when build capacity is unavailable. Create draft first; after required build and focused proof pass, wait for non-null `mergeable`, mark ready, and verify CI attached to pushed head. Requested landing of own draft includes marking ready once those requirements pass.
- Merge-ref startup failure cannot rerun; hourly PR CI sweeper re-fires, or authorized close/reopen after verifying missing attachment.
- No rebase just for advancing main. Refresh for conflict, failing guard, explicit request, material stale-base risk only.
- Conflict repair: record last passing run/tested head, resolved delta, affected contracts in existing preparation evidence. Reuse unchanged-input proof; run affected checks, not every completed suite. Older run ≠ current-head CI or gate waiver. Admission succeeds → merge before optional polish/cleanup.
- UI/native translation memory + locale metadata: post-merge locale workflow owners. Check hosted review bundle size; remove accidental generated output via owner, never truncate input or silently exclude authored changes.

## Evidence media

- Authorized upload: read [media upload reference](media.md) for feature detection, commands, formats, fallback.

## Red main and inherited failures

- Red `main` = emergency within main-repair scope, not a prerequisite to an unrelated authorized landing. For that repair: fresh worktree; exact failing check + focused tests locally (Testbox only for uncovered environment need, immediate grant). Push proven fix directly to `main`, no PR/auto-merge wait; deterministic breaks and flakes alike. Ruleset refuses direct push → PR + report refusal. Affected merge refs need fresh push after fix.
- Main pushes run every lane; that run is the main baseline (upstream: full main CI hourly).
- PR CI = default broad proof. Before PR: follow the [Platform proof policy](../../platform-testing/SKILL.md#proof-policy). Do not hold ready PR for broad pre-PR suites.
- Prefer bounded local proof on a qualified, available host. Crabbox/Testbox may cover expensive checks, busy/unqualified hosts or environment gaps; acquire only when ready and capacity is granted promptly. Queue → stop task-owned allocation, use PR CI or a safe local scope; preserve uncovered requirements and secretless isolation for untrusted source. Never chain provider fallbacks.
- Fix PR-caused failures; route unrelated/pre-existing failures through the authorized exception below, without making their repair a landing dependency. Read failure classification before attribution.
- PR CI runs every planned job to completion. `pr-failure-report` + `platform/ci-gate` summary classify failed jobs against the newest completed main push run:
  - **pre-existing, matching failure signatures:** no further attribution. Native admin route may cite table run id + rows as evidence.
  - **pre-existing, job name only:** signatures not compared; inspect failing tests against main run before attribution.
  - **unknown** (scope differs/no comparable main job) or **new:** treat as PR-caused until shown otherwise.
- Attributed inherited-only reds use the [authorized pre-existing-failure route](#authorized-pre-existing-failures); name failures in PR. Matching-signature evidence or a maintainer's concrete scoped attribution can establish unrelatedness as described there; the table is not the only attribution source. New/unknown failures require investigation, not silent relabeling; PR-caused failure does not select inherited-failure exception.
- Read the exact failed run and job, fix PR-caused failures and run the affected tests locally before pushing. This repair loop does not apply to already-attributed unrelated failures.
- The inherited-failure exception never covers PR-caused failures, including tiny lint, type, or stale-expectation failures. Repair them before landing; promising a later main fix does not establish unrelatedness.

### Delegated CodeQL dismissal requests

- A CodeQL failure is a security gate, not an inherited-CI exception. Inspect the exact alert, query, data flow, trusted checkout identity, dependency lock, script policy, cache restore/save behavior, and workflow permissions before classifying it. Prefer a source fix when the flow is not proven safe.
- When a repository security administrator agrees that the alert is a false positive but the caller lacks direct dismissal authority, request delegated dismissal with GitHub's code-scanning API. `create_request` must be a JSON boolean, so use `-F`; keep the dismissal comment at **280 characters or fewer**:

```bash
comment='Trusted release tooling is pinned to github.workflow_sha, uses a frozen lockfile with scripts disabled, restores but never saves its dependency cache, and has contents:read only.'
(( ${#comment} <= 280 )) || { echo 'CodeQL dismissal comment exceeds 280 characters' >&2; exit 1; }
gh api --method PATCH \
  repos/arcforgelabs/platform/code-scanning/alerts/<alert-number> \
  -f state=dismissed \
  -f dismissed_reason='false positive' \
  -f dismissed_comment="$comment" \
  -F create_request=true
```

- HTTP 400 commonly means `create_request=true` was omitted or encoded as a string; HTTP 422 commonly means the comment is too long or a field is invalid. HTTP 409 means GitHub reports that a request already exists: do not submit another. Read the alert again to distinguish open from dismissed; if the pending request is not visible to the caller, record that visibility limit and ask a repository security administrator to inspect it. If an urgent release-tooling repair is otherwise proven and an authorized administrator explicitly lands it while the request is pending, record the exact alert, reviewed head, classification, request state, and reason; never describe the alert as dismissed until GitHub reports it dismissed.

## Review, prepare, merge

For an ordinary main-targeted PR, use the [exact-head sequence above](#checkout-and-source).
Record the independent review and focused proof in PR Evidence. Preparation binds
that evidence to the head; it does not assert green CI. Mark an authorized PR ready
so required CI runs, then use `merge-run` only when that exact head passes.
No auto-merge or administrative route is available in the wrapper.

The protected client must admit the merge without an unprotected fallback.
Private repository reads use Octopool's caller-authenticated route. The
protected client loads its effective rewrite policy and selects the transport;
a valid empty policy can select native GitHub CLI dispatch inside Octopool.
Do not invoke raw GitHub CLI or require REST for ordinary landing.
If the protected writer refuses the request, retain the intent and reconcile the
remote state before another attempt. Do not substitute raw GitHub CLI.

For an attributed failed-CI case with explicit scope, use the separate
[Platform exception runbook](../../../../docs/github-alignment/platform-landing.md#p18p20-inherited-ci-exception).
This is not an option on the wrapper.

#### Authorized pre-existing failures

- **Authorization:** a scoped maintainer instruction to merge despite unrelated/pre-existing CI is sufficient human authorization for this supported exception. A standing scoped land instruction also covers the exception once every remaining failure is attributed to baseline. Do not ask for magic words such as "admin bypass" or another confirmation. A readiness question alone is not land authority.
- **Evidence:** accept matching-signature baseline evidence or the maintainer's concrete scoped attribution of the identified failures and why they are unrelated. Record the attribution using the [Platform exception evidence requirements](landing-recovery.md#authorized-pre-existing-failures), consistent with observed head/run/jobs and unchanged source inputs; retain real artifacts and actual scoped-check results, never invent them. A bare "ignore CI" does not establish unrelatedness. Contradictory evidence, new attempts, and unidentified/new failures still require investigation; do not silently classify them as inherited.
- **Route:** Platform’s `scripts/pr` does not implement this exception. Record the evidence in one PR comment, then one head-pinned REST squash merge, as [Platform landing P18–P20](../../../../docs/github-alignment/platform-landing.md#p18p20-inherited-ci-exception) says. Not ordinary passing-CI admission, not `gh pr merge --admin`. Product findings, enforced reviews, security never waived.
- Writer needs native verified admin authority, or repository write + active org membership + live bypass for every effective CI gate ruleset. Delegated rule: active repository-owned branch ruleset, only GitHub Actions `platform/ci-gate` (integration `15368`), `current_user_can_bypass` = `always`/`pull_requests_only`. Mixed review/security policy or missing/revoked grants refuse. Bypass = capability, not human approval; no self-supplied grants, permission changes, credential substitution, bot org-admin upgrade, or broadened review/security bypass.
- Classic branch-protection discovery is not a landing prerequisite. Do not request `/branches/main/protection`, require proof that a legacy rule is absent, or elevate the writer to inspect it. The native helper retains applicable check/review/security evidence and live CI-only bypass authority; Native per-PR required-check markers preserve other observed requirements through the existing latest-run/publisher checks; they do not prove an unreported requirement is absent. GitHub evaluates actual permissions and applicable enforcement at the exact-head merge request. A provider refusal remains a real refusal, with retained-outcome reconciliation before another attempt. No credential substitution, caller-supplied policy snapshot, or repeated approval.
- Matching-signature table run id + rows replace extra causal attribution; still populate native evidence schema. Job-name-only → compare tests with main first. New/unknown → PR's until disproven. Never relabel failed CI green.

#### Decision examples

| Request and observed facts                                                                                                                                                                     | Required decision                                                                                                                                                                                              |
| ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| "Merge PR 123 despite CI: the cache test fails identically on main; this PR only changes the unrelated CLI help." Exact failed attempt and scoped attribution agree with the inspected inputs. | Select `pre-existing-failure`, prepare the native evidence, retain failed CI, and use the protected exception route without another approval or repairing main first. All other gates still apply.             |
| "Is PR 123 ready?" Matching-signature baseline failure is already documented.                                                                                                                  | Assess readiness and explain the available exception; do not submit a merge without scoped land authority.                                                                                                     |
| "Merge PR 123, ignore CI." A failing test exercises code this PR changed, or the failure has not been identified.                                                                              | Land scope is present, but inherited-failure evidence is not. Investigate; fix a PR-caused failure rather than inventing baseline attribution.                                                                 |
| "Merge despite that unrelated cache failure." A required review is missing or security clearance failed.                                                                                       | Keep the review/security gate blocked; the CI instruction does not waive it.                                                                                                                                   |
| The first request has qualifying evidence, but the protected writer refuses dispatch.                                                                                                          | Report the precise capability refusal, retain authorization and any outcome, and use only supported recovery. No renewed-consent loop, unrelated repair detour, or raw writer workaround; do not claim merged. |

### Completed-evidence follow-through

- Diagnose CI with fresh, narrow check/run JSON for the exact head and inspect the failed job logs. Address substantive human/bot findings; resolve fixed conversations.
- ClawSweeper advisory: no comment, score, completion, freshness prerequisite. Check live rules/review state before claiming required human approval; bypass ≠ authorization to skip enforced review.
- Non-main target: no `prepare-run`/`merge-run` (base = main). Review artifacts + exact base/head CI, revalidate remote head, authorized `gh pr merge --squash --match-head-commit <verified-sha>` (Platform allows squash only: `tofu/github/public-repo.tf`).

## Recovery and closeout

- Accepted/uncertain intent, head replacement, lost response, locks, pending completion, cleanup: read [recovery and closeout](landing-recovery.md#recovery-and-closeout) before acting.
- Never blindly retry merge, erase receipt, clear locks, or remove live-cwd worktree. Verify remote merge + main ancestry. Preserve native cleanup refusals and unknown ownership; report retained path/blocker.
