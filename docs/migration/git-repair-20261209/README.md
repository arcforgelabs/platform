# Git repair — migration checkpoint

Samuel paused this task for the Haven VPS migration on 9 December 2026. This branch preserves task files only. It is not a host backup, a release, an approval or a deployment. Do not merge the evidence archive into main.

## Current result

- Git on c235hc still needs repair. The failure cause is unknown.
- [PR #2112](https://github.com/arcforgelabs/platform/pull/2112) merged the read-only evidence check as `44ac05f9e00a255d9faaccc26f6f085f676051fb`.
- Independent review found no P0–P2 issues. The 45 focused tests, 173 controller tests and required hosted checks passed before merge. No tests were repeated for this checkpoint.
- The evidence check does not invoke apt. It cannot renew a consumed plan or replay the failed repair.
- The 9 December installed status still reports this source inactive. Full-role success remains `c45aa50263affc28c6a5c556b35a3e090c7e5c7b`. The installed source floor now reports `fc83ea9e3b68fac56946726ef24ec949d8145c98`. The older installation record must not be reused blindly.
- The task journal, `2026-12-08-git-repair-client`, has no jobs without an end receipt. It remains open for the unfinished task. No installation, repair, reset, rollback or new approval started during this checkpoint.

## Files preserved

`evidence.tar.gz.age` holds 148 files:

- This task’s receipts, queue records and private logs.
- Native review, preparation and merge records for PR #2112.
- Temporary test results and package-source proof.
- The verified candidate and rollback package files.
- A file manifest with original paths, sizes and SHA-256 values.

The encrypted archive SHA-256 is `2b002896bb99e393432bd9d3951c676d2dd666bc00895e867ece4a1e9421b63f`.

The archive uses the three existing YubiKey recipients and the current gateway recipient from this repository. No private key was created or copied. The retired gateway recipient was not used. No host credential files, OpenClaw databases, general VPS files or unrelated task files were included.

The local package check verified every archived file against the manifest. Remote download verification is recorded in `remote-verification.json`. Decryption with a real recovery key was not tested in this session.

The archive opens with the existing age tools and any one matching recovery key. For the YubiKey procedure, see [age recipients](../../../secrets/age-recipients/README.md). Decrypt into private scratch, inspect `manifest.json`, and check its hashes before use. Do not publish the decrypted logs.

## Companion skill

The unpublished skill work is preserved at [migration/git-repair-skill-20261209](https://github.com/arcforgelabs/agent-skills/tree/migration/git-repair-skill-20261209), commit `660c820416ce1a1af3f51e46a7c13385cce121b9`.

This branch does not update or merge [agent-skills PR #5](https://github.com/arcforgelabs/agent-skills/pull/5). That PR remains separate and unfinished.

## Resume after migration

1. Arc restores this checkpoint and verifies the archive hash and manifest.
2. Arc verifies the new Haven identity through the existing admitted operator route. This archive does not enroll that identity or copy its credentials.
3. Arc checks the installed source floor and chooses reviewed main source that retains the diagnostic fix.
4. Samuel completes the required exact-source YubiKey sign-in. Arc reviews the role preview before installation.
5. Arc runs the existing read-only evidence check and identifies the actual failed stage.
6. Arc prepares the smallest repair justified by that evidence. The original consumed operation stays blocked from replay.

The failed repair was job `20261208T124618Z-12301889`. Its read-only follow-up was `20261208T124722Z-b4736122`. The grant closed after failure. No reset or new repair plan is implied by this checkpoint.

The Owner notice reached Samuel’s Telegram. Critical-page delivery and appending the notice receipt to the remote journal remain unverified. Those gaps remain open.

## Scope limit

This checkpoint protects this conversation’s task files. It does not prove the whole VPS, all workspaces, chat history, credentials or other sessions are ready for migration. Keep local copies until the migration owner accepts the wider backup.
