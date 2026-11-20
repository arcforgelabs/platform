# Platform landing recovery

## Authorized pre-existing failures

Use the [Platform exception runbook](../../../../docs/github-alignment/platform-landing.md#p18p20-inherited-ci-exception).
The Platform wrapper does not handle this exception. Do not use upstream admin
flags or upstream receipt schemas as Platform commands or admission evidence.

## Recovery and closeout

The Platform wrapper has four commands: `workspace`, `review-init`,
`prepare-run`, and `merge-run`. It does not implement auto-merge, queue
recovery, dependency materialization, or native recovery and cleanup commands.

1. Run `scripts/pr workspace <PR>` from trusted source to find the artifact
   directory. Preserve the merge intent and any observed outcome.
2. If a request failed or its response was lost after intent creation, read the
   PR and current main through the admitted route. Check repository, PR
   number, reviewed head, merge state, and merge commit. If merged, verify the
   commit on main and check the landed content and main CI using the
   [ordinary landing runbook](../../../../docs/github-alignment/platform-landing.md#ordinary-protected-landing).
   If the head differs or the result remains ambiguous, report the discrepancy
   and refer the original intent to the operator. An open PR alone does not
   prove that the request failed. Do not clear the intent or resubmit blindly.
3. If the head changes before dispatch and there is no unresolved intent,
   retain prior evidence and repeat review and preparation on the new head.
   Do not remove a populated or active review worktree.
4. After verification, retain required evidence and clear only task-owned
   disposable files and worktrees whose owners have released them. Preserve
   shared files, unrelated work, and all unresolved intents. Never force
   removal or bypass the worktree's managing owner.
