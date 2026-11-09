# Clownfish retirement

[Platform #906](https://github.com/arcforgelabs/platform/issues/906) owns full retirement.
Samuel approved production changes, dedicated credential revocation, and fork archival on 9 November 2026.
Do not dispatch new Clownfish work or restore its workers and schedules.

## Maintained behavior

[Upstream Clownfish](https://github.com/openclaw/clownfish) was archived on 18 October 2026.
[ClawSweeper PR #201](https://github.com/openclaw/clawsweeper/pull/201) transferred the cluster repair function on 26 May 2026.
This does not establish complete feature parity. Barnacle has a separate lifecycle role.
Verify required ClawSweeper behavior before removing its only working route.
Do not create another Clownfish implementation.

## Verified starting state

The 9 November inspection found these facts at Clownfish main `befbfeae230a09c1f5a7609e2f7d9292b6b020fb`:

- GitHub reported zero queued runs and zero active runs.
- Worker, batch, and result publication workflows remained active.
- Latest publication run [42532530142](https://github.com/arcforgelabs/clownfish/actions/runs/42532530142) found no missing cluster results.
- [PR #9](https://github.com/arcforgelabs/clownfish/pull/9) already moved three unique Dictate jobs to the closed lifecycle.
- Six result ledgers and their three job records remain in Git.
- Eight hosted artifacts remained available, with expiry on 12 January 2027.
- One open PR and all remote branches remained accessible.
- Repository metadata listed two model secrets and ten Clownfish variables.
- Repository hooks and environments were empty.

These facts do not prove complete retirement.
A verified Git bundle retains all observed branches and their history in private custody.
Raw hosted artifacts stay in private custody. Do not put transcripts or credentials in this document.

## Completion gates

Record each gate and its evidence in #906:

1. Complete the source and installed-use inventory with the existing bot and deployment owners.
2. Reconcile jobs, publications, and unique unpublished work before stopping workers.
3. Remove active callers and dedicated dependencies through reviewed source and the admitted deployment route.
4. Remove dedicated credential copies and grants. Preserve shared credentials and other consumers.
5. Prove necessary maintained behavior. Report material gaps before removing their only working route.
6. Verify no active callers, dispatches, jobs, schedules, services, or required dependencies remain in the inspected scope.
7. Archive the fork after its active dependencies are removed. Preserve history and historical job records.

A merged source change does not prove deployment, credential revocation, or archive completion.
The secret register retains existing entries until live removal is verified.
Organization credential metadata requires its existing authorized route. An API denial does not prove absence.
No credential scope expansion or personal-token substitution is part of this retirement.
