# Retire Bitwarden Secrets Manager after step 4.3

Use this checklist only after remint proves that every surviving consumer reads OpenBao and completes its real job.
This document grants no permission for a live change. All boxes below start unchecked.
Keep Bitwarden Password Manager for people.

Related: [platform#215](https://github.com/arcforgelabs/platform/issues/215),
[platform#221](https://github.com/arcforgelabs/platform/issues/221),
[platform#30](https://github.com/arcforgelabs/platform/issues/30).
This is the retirement detail for master order step 4.3 and issue #221, order item 5.

## Owners and records

[PR #460](https://github.com/arcforgelabs/platform/pull/460) owns the remint proposal.
Use its [remint playbook](https://github.com/arcforgelabs/platform/blob/cursor/openbao-remint-221-d267/docs/secrets/remint-playbook.md)
for the remint order, paths, consumer gates, provider revokes, and way back.
Before live use, require its approved replacement on `main`.
Do not use a draft as approval or repeat a completed remint step here.

The OpenBao owner on #221 supplies the consumer and revoke evidence.
The retirement owner on #30 records each removal and the final result.
[register.toml](register.toml) remains the only record of long-lived keys and dates.

For each live action, use a [Deploy record](../tracking.md#deploys)
with the [Deploy form](../../.github/ISSUE_TEMPLATE/deploy_record.yml).
Record the exact target, source commit, Samuel's typed go, method, result, and way back.
Link the record from #30 and #221. Use names, dates, counts, and evidence links only.
Never export values or include token text, passwords, or secret-bearing output in evidence.

Samuel must give a typed go for **each named deletion or revoke** before it starts.
One go for a batch must name every item. A merge or another agent's message is not that go.
Privileged provider writes use approved repository tools on prod-forge-gateway.
If no approved removal tool exists, stop and record the gap on #30.
Samuel handles approved human-vault deletions. Agents never hard-delete data files.

## 1. Prove that retirement can start

- [ ] Read the latest #215, #221, #30, and approved remint records.
- [ ] Confirm that #221's prerequisite gates passed. Link the evidence; do not rerun their setup here.
- [ ] Link a successful OpenBao read and useful job result for every surviving consumer.
- [ ] Include the policy export tool that used the `tailscale-policy-read` machine account.
- [ ] Confirm that each old provider key fails after its approved revoke. Link its Deploy record and consumer recheck.
- [ ] Account for shared keys and every consumer before accepting a revoke result.
- [ ] Find Secrets Manager references in code, scheduled jobs, service settings, and build jobs.
- [ ] Include `bws`, `BWS_ACCESS_TOKEN`, machine accounts, and secret-reference names in that search.
- [ ] Use searches that report file paths or reference names only. Do not print matching secret values.
- [ ] Remove active dependencies through approved changes. Record a reason for each history or documentation match that remains.
- [ ] Run each affected consumer through its normal start or next scheduled job with Secrets Manager access absent.
- [ ] Confirm that each job reads OpenBao without a saved Bitwarden value or fallback.
- [ ] Record the job, host, time, source commit, read evidence, and useful result on #221.

Stop if a consumer, reference, or old key lacks evidence.
A code search or an empty project alone does not prove that consumers work.

## 2. List the exact retirement targets

- [ ] List every Secrets Manager project, stored secret, machine account, and access token from metadata only.
- [ ] Confirm that the inventory view covers the whole organisation. Stop if access limits hide any objects.
- [ ] Include secrets outside projects, shared access, and machine accounts with access to more than one project.
- [ ] Match each secret to its consumer and remint evidence, or record why it has no surviving consumer.
- [ ] List Bitwarden copies outside Secrets Manager separately, including Cloudflare master copies in human vaults.
- [ ] Match each copy to its named deletion, responsible person, typed go, and Deploy record.
- [ ] Recheck this list against the current service before the first deletion.

Do not create an export or backup of old values for this checklist.
After provider revoke, a new mint is the way back. An old copy cannot restore the revoked key.
Do not keep a Cloudflare master copy in Bitwarden as a fallback.

## 3. Delete copies, then prove every project is empty

- [ ] Obtain Samuel's typed go for each named Bitwarden copy deletion.
- [ ] Open its Deploy record before the deletion.
- [ ] Delete only the approved copy through the approved method.
- [ ] Have Samuel delete each approved human-vault copy.
- [ ] Verify each deletion from metadata. Record the result without the value.
- [ ] Check every project, including projects with no known consumer.
- [ ] Record zero stored secrets for each project and zero secrets outside projects.
- [ ] Resolve any retained or recoverable copy under the approved deletion method before declaring storage empty.
- [ ] Record the time, scope, counts, and verifier on #30.
- [ ] Recheck affected consumers after copy removal. Link their OpenBao reads and useful results.

Stop before account or project removal if any secret remains or any count is unknown.
An empty-project claim must cover the whole Secrets Manager organisation.

## 4. Remove access tokens, machine accounts, then projects

Follow this order. Keep project metadata available until its empty proof is recorded.

1. [ ] Obtain Samuel's typed go for each named machine access-token revoke.
2. [ ] Record each revoke in its Deploy record.
3. [ ] Verify that each old machine token no longer gives access, without printing the token.
4. [ ] Record removal of local token copies through the approved method. Agents must not hard-delete data files.
5. [ ] Obtain Samuel's typed go for each named machine-account deletion.
6. [ ] Delete the approved accounts after all their tokens are revoked. Record each result in its Deploy record.
7. [ ] Recheck every project for zero secrets and zero remaining machine-account access.
8. [ ] Obtain Samuel's typed go for each named project deletion.
9. [ ] Delete only the approved empty projects. Record each result in its Deploy record.
10. [ ] Confirm zero projects, zero machine accounts, zero usable machine tokens, and zero stored machine secrets.
11. [ ] Repeat the dependency check and real consumer runs from section 1. Record the results on #30.

Stop on an unexpected object, a failed removal, or a failed consumer run.
Do not continue to shutdown with a partial result.

## 5. Update the register from observed results

Make these changes in a separate, reviewed change linked to the Deploy records.
This checklist does not change the register or claim a live state.

- [ ] Keep `bitwarden-sm-token` in `state = "retire"` until its last token and stored copy are gone.
- [ ] Keep a real `check_by` or `retire_by` date while removal remains open. Record the reason for a delay.
- [ ] Remove that row only after its revokes and copy removals pass their checks.
- [ ] Keep the replacement `tailscale-policy-read` row. Confirm its approved OpenBao location, state, and real dates.
- [ ] Keep `cloudflare-master` while its replacement remains live. Update its location, path, and rotation dates from remint evidence.
- [ ] Remove Bitwarden from location fields only after the matching copy deletion passes its check.
- [ ] Keep other replacement rows and their dates. Do not remove a live row because its old copy was deleted.
- [ ] Leave unrelated retirement rows with their owners. This checklist does not prove their removal.
- [ ] Run `python3 -I scripts/secrets/expiry-watch --check` for the register change.
- [ ] Link the register commit and check result from #30 and #221.

## 6. Shut down Secrets Manager and close its supplier line

- [ ] Require the empty-storage, access-removal, dependency, consumer, and register evidence above.
- [ ] Obtain Samuel's separate typed go to turn off Secrets Manager for the named organisation.
- [ ] Record the shutdown method and way back in a Deploy record before the action.
- [ ] Turn off only Secrets Manager through the approved method. Verify the result.
- [ ] Confirm that Bitwarden Password Manager, human vaults, sign-in, and recovery still work.
- [ ] Obtain Samuel's separate go to close the Secrets Manager supplier line.
- [ ] Link the supplier record in [arcforgelabs/business](https://github.com/arcforgelabs/business/issues).
- [ ] Confirm that the closure affects only Secrets Manager charges and service. Keep Password Manager active.
- [ ] Record the supplier result and final Deploy links on #30.
- [ ] Mark #30 complete only after all gates pass. Link the result from #221 and the #215 clean-up line.

If a gate fails, stop and record the next action on #30.
Do not restore revoked values from Bitwarden. Use the approved remint recovery path for a separate live change.
