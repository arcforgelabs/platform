---
name: platform-pr-maintainer
description: "Review, triage, repair, or land Platform issues and pull requests with current-source evidence and the native maintainer workflow."
---

# Platform PR Maintainer

- Requested issue/PR operation only. Root `AGENTS.md`: repair, product, source-trust, approval policy. This skill: GitHub workflow and maintainer authority.
- Pasted ref ≠ publication permission or scope expansion.

## Maintainer authority

- **Red `main` is an emergency, not an unrelated landing prerequisite.** Push proven red-`main` fixes directly to `main` within repair scope. For a scoped maintainer instruction to land despite unrelated/pre-existing CI, select the [inherited-failure exception](references/landing.md#authorized-pre-existing-failures); do not demand special wording, renewed approval, or repair/rerun unrelated main CI first. Human authorization, failure evidence, and the protected writer's execution capability are separate checks.
- Repair-and-land authority covers internal scheduling, database admission, lifecycle design, risk, verification. In-task bug fixes (including compatible SDK fixes) and backed-up repairs removing only invalid or unreachable data need no renewed approval.
- Bulk close/reopen above 50 items needs explicit count and scope.
- Advisory workflows need explicit security request.
- Live changes require a Deploy record and the admitted Platform route. A source merge never deploys or installs these tools.

## Select the scope

- **Review/triage/list:** read-only; explain change/findings/proof/uncertainty. Edits, assignment, labels, comments, closes need authority.
- **Local fix only:** investigate, repair and validate locally. Arc Forge end-to-end source work includes authorized PR delivery. External upstream contributions need explicit approval.
- **Land/ship/autonomous repair:** source proof → review → native submission → verified merge. Track pending requests; repair PR-caused CI/conflicts under same authority, route attributed inherited CI through the exception above. Accepted auto-merge ≠ done. Preserve credit/unrelated work; root gates remain, no repeat routine permission.
- **Queue/discovery:** read [triage](references/triage.md). Batch live reads/shared discovery; named PR ≠ queue sweep.
- **Author/regression attribution:** [author and provenance research](references/attribution.md); account age/history conditional.
- Lead hands-on; bounded useful workers, serialized checkout/refs + GitHub writes. No user-owned app tasks hiding internal subtasks. Preserve stalled worker patches/claims/proof before takeover/reassignment.

## Inspect the actual item

- Start `git status -sb`; preserve unrelated work. Use the local `gitcrawl` archive and narrow live JSON. Use native `gh` for private Platform issue, PR, diff and CI inspection. Use `octopool gh` for pooled public repository reads.
- Reuse the existing base/task worktree. Missing history does not require another clone: use the [filtered history and workspace route](references/landing.md#checkout-and-source).

```bash
"${OCTOPOOL_GH_PATH:-gh}" pr view <pr> --repo arcforgelabs/platform \
  --json number,title,state,body,author,assignees,baseRefName,headRefName,headRefOid,files,comments,reviews
"${OCTOPOOL_GH_PATH:-gh}" issue view <issue> --repo arcforgelabs/platform \
  --json number,title,state,body,author,assignees,comments
```

- Assignment: [triage](references/triage.md#assignment), before deep work. Mention other assignees; preserve ownership. Account/activity research conditional.

## Establish the outcome

- Read owner, entry points, callers, siblings, tests, docs, history, current main; inspect determining dependency contracts. Codex: root's personal source inspection. Contrary evidence → investigate before defending. No invented matrix/alternative.
- **Already fixed:** prove current-main repair; canonical commit/PR + matching source/runnable proof. For released/candidate status, use [fix-inclusion tracing](https://github.com/openclaw/openclaw/blob/7433a587a800e8089a93f202eeaa844afbadc373/.agents/skills/release-openclaw-maintainer/references/fix-inclusion.md). Closure authority → comment evidence + close; otherwise report.
- **Real defect:** reproduce → repair owning invariant → prove path/siblings. Simplification over symptom guard; size/LOC ≠ correctness gate.
- **Useful PR:** improve editable branch; unsafe → authorized credited replacement before closure. Replaced ancestry → maintainer-owned replacement, never squash contributor PR.
- **Uncertain/product decision:** state gap; no speculative merge/automatic out-of-scope close.
- Proof + source-trust/host route: `$platform-testing`, [landing](references/landing.md#red-main-and-inherited-failures). Focused proof → ready PR; PR CI = broad proof. Prefer bounded local proof on a qualified, available host. Deliberate remote proof can cover expensive checks or environment gaps; queues → stop task-owned allocation, use PR CI or a safe local scope, preserve uncovered requirements. Never execute untrusted source locally. Optional live gaps → meaningful boundary proof + limitation; explicit live, external API, authenticated-risk proof mandatory. Mocks/skips/old head ≠ live.
- Added or changed error, empty, or loading states: [state-by-state capture](references/media.md#error-empty-and-loading-states), including copy-only edits and real-channel notice/link forms.
- Behavioral changes: [boundary-proof contract](https://github.com/openclaw/openclaw/blob/7433a587a800e8089a93f202eeaa844afbadc373/docs/help/testing/writing-tests.md#prove-behavior-at-the-owning-boundary) + `$test-audit`. Requested behavior and repo standards: check separately.

## CODEOWNERS review

- `CODEOWNERS` routes review; inspect live enforcement. Restricted/security paths + material product/behavior/security/ownership changes need listed-owner involvement where that owner is staffed. Platform SecOps is an unstaffed routing label for security concerns and future external reviews, not an approval queue. For a concrete concern, obtain focused independent security assessment and address the findings; do not wait for a team response. Keep enforced CI, non-maintainer gates and explicit holds.
- ownership/review governance: verified active organization-admin direction also qualifies; repository admin/bypass alone does not. Neither route waives enforced reviews.

## Review and publish

- Before committing or landing nontrivial code, use the [selected local review route](https://github.com/openclaw/openclaw/blob/7433a587a800e8089a93f202eeaa844afbadc373/docs/reference/pull-request-review-flow.md#local-review-before-a-pr). Resolve likely or high-impact findings unless the user opts out; explain declined low-risk findings in one line. Review-only: independent pass only when requested, no extra mandatory CLI pass.
- If review times out without a report, continue the authorized work. For a tested, staged repair, commit and push to the authorized PR branch for CI rather than wait for another push instruction. A worker stopping its review does not end the parent’s task.
- Reopen review for substantive changes/unresolved concerns, not patch-identical rebase/mechanical head change. Address real human/bot findings; explain rejections. Bot scores/Rank-up lists create no separate obligations. ClawSweeper advisory; never wait for comment to land.
- Current PR template: plain problem/impact; inventories in diff/details. Keep risks, migrations, actions, proof, gaps, credit current; explain material tradeoffs. No invented internal-only user benefit or universal LOC/provenance/alternate-fix essays.
- `CHANGELOG.md` release-owned; release-note context in PR/commit. Agent transcripts only on explicit request.
- Public mutation: verify author/committer + writer. Set `OCTOPOOL_NO_FALLBACK=1` for the `octopool gh` call. Pass real `--body-file <path>` payloads because the proxy cannot forward stdin. Read changed bodies back fresh and verify exact nonempty bytes. Authorized scope only. Update existing comments or bodies without creating duplicates.
- Publication/merge: read [landing](references/landing.md) (media, exact-head CI, native workflow).
- Verify remote merge/closure + source. Report problem, owning change, proof/gaps, credit, linked final state in prose; worthwhile follow-ups only.

## Finalize and clean up

- Never remove worktree holding live session cwd, including yours or subdirectories. Child `cd`/cwd override does not move parent. Retain until owner exits/releases cwd; report path.
- Verified outcome → remove task logs, receipts, proof archives, `.crabbox`, scratch, finished worktrees via [native closeout](references/landing.md#recovery-and-closeout). No retention/archive/export/handoff just for removal.
- Remove created worktrees once work/PR lands, unless immediately needed next; never remove a live-cwd worktree.
- Every task: findings in chat/stdout; files only for deliverables/tool/proof/recovery needs, state purpose/reuse. Pre-merge proof mandatory; optional follow-ups never hold completion.
- Preserve requested deliverables/retention, unfinished source + necessary recovery state, active/live/unknown owners, credentials, agent state, shared dependencies.

## Platform differences

This skill follows upstream [7433a587](https://github.com/openclaw/openclaw/tree/7433a587a800e8089a93f202eeaa844afbadc373/.agents/skills/openclaw-pr-maintainer).
Read [Platform service differences](../../../docs/github-alignment/platform-landing.md) before a native command.
That guide owns the complete difference list and migration rules.

- The native engine replaces the Python port. Review, correction, preparation, source selection, locks and recovery follow upstream.
- Platform uses native GitHub CLI for ordinary private reads. Protected writes and writer-specific observations use Octopool with fallback disabled. Run the [workstation preflight](../../../docs/github-alignment/platform-landing.md#windows-preflight) to check both routes.
- Platform selects completed hosted evidence by default. Auto-merge stays disabled.
- Platform uses native Git worktrees. Source review must not start Gateway schema changes.
- Platform CI owns product proof. Upstream local builds, Testboxes, Crabbox gates and release dispatch are unavailable here.
- Hosted ClawSweeper refuses this private repository. Optional local ClawSweeper or autoreview does not replace required independent review.
- Platform has no automatic inactivity closure. Barnacle reason rules cover outside authors. Release, Team and Night Watch procedures stay upstream-only.
