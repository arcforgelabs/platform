# X Forge Perforce backup stack

This stack owns the private R2 bucket `xforge-p4-backup` only.
Samuel selected option B in platform#149: temporary account-wide setup access,
then a bucket-only backup writer. Backblaze remains the return path until
the migration passes its restore and observation gates.

## Resources and outputs

`cloudflare_r2_bucket.p4_backup` uses Standard storage and the `oc` location
hint. `prevent_destroy` protects the bucket from an accidental stack delete.
This stack creates no account token and stores no backup key in its state.

The outputs are `bucket_name` and `restic_repository`. The repository address
keeps the existing `/p4` prefix. The workstation receives its keys through
the approved secret delivery path, not stack outputs.

## Class: `pull_request`

The runner plans this stack with its own state key, its own read-only state
bucket credential, and `PLAN_REFRESH=false`. It receives no Cloudflare API
token. This follows the bootstrap plan design. The plan compares code with
recorded state; it does not detect provider drift.

The stack is absent from `platform_apply_stacks` and `APPLY_STACKS`.
A merge does not create the backup bucket or a backup key.
An approved operator apply refreshes the real provider state.

Before installation, verify that the live state contains no backup secret.
The 25 October setup record reports that this stack was never applied.
If later evidence shows a token in state, stop before enabling pull request
plans. Review the state transition separately; do not expose that state to
pull request code.

## Credentials

Keep each gateway credential file root-owned with mode `0600`.
See [gateway access](../../docs/gateway-access.md) for the permitted commands.
The gateway has no operator root shell or sudo password.

- Plan: `platform-xforge-p4-backup-plan`, object read on
  `arcforge-platform-tfstate-xforge-p4-backup` only. Its file is
  `plan/xforge-p4-backup.env`, with the S3 fields and `PLAN_REFRESH=false`.
  Do not retain the old account-read or token-read permissions.
- Setup: `platform-xforge-p4-backup-apply`, object write on that state bucket
  and `Workers R2 Storage Write` for bucket administration. Limit it to the
  verified gateway egress addresses and a maximum lifetime of one day.
  Revoke it immediately after the apply, including after failure.
  The shipped rotation plan excludes this token so rotation cannot renew it.
  It must not contain `Account API Tokens Write`.
- Backup: `xforge-p4-backup-restic`, object read and write on
  `xforge-p4-backup` only. It has no bucket administration or token-management
  permission. Use the existing mint tool with `--any-ip` because the
  workstation has no fixed address. All provider writes still run on the
  gateway, never the workstation. Set a 90-day expiry and record its actual
  dates in the secret register after creation.

A bucket-only writer can still delete or overwrite backup objects.
It cannot change other buckets or remove the deploy-log retention lock.
Account-wide setup access can remove that lock, so it must remain temporary.

## Bring-up

1. Read the current setup record in [platform#149](https://github.com/arcforgelabs/platform/issues/149#issuecomment-6485528699).
   Verify current gateway files, state and egress before a live change.
   The historical state bucket and encrypted passphrase do not need a new
   bootstrap apply merely because the backup bucket is still absent.
2. Review this source change, including the workflow edit, with Samuel.
   Keep the main-workflow plan gate intact; platform#56 prevents a normal
   gateway plan for a pull request that changes that workflow.
3. Prepare a Deploy record and obtain the go for its exact merged commit.
   Use the approved parent-key read path for each mint operation.
   See [gateway access](../../docs/gateway-access.md).
4. Place the restricted plan credential before installing the runner lists.
   Install the reviewed role through `sudo -n platform-role-self <main commit>`.
   Use the current encrypted state key from merged main.
5. Mint the one-day setup credential through the installed mint tool.
   Apply a copy of merged main with
   `sudo -n platform-tofu apply tofu/xforge-p4-backup`.
   Expect one bucket create, no account token, and no delete.
   Stop if the plan differs. Revoke the named setup token after the attempt:
   `sudo -n mint-token revoke platform-xforge-p4-backup-apply --env-file /etc/arcforge/secrets/platform/apply/xforge-p4-backup.env`.
   Verify both token removal and credential-file removal.
6. Verify the protected delivery route before minting the backup key.
   The installed operator commands cannot export a root-only handoff file
   to Bitwarden. Do not assume that `--env-file` completes delivery.
   A reviewed delivery job or another approved protected route is required.
   Then mint the bucket-only backup key separately and deliver its S3 fields
   into Bitwarden `Cloudflare | R2 xforge-p4-backup-restic`.
   Do not print the fields or send them through chat.
   Prove key renewal and workstation vault access before the switch.
7. Record the apply, key scope, expiry, revocation and delivery results.
   A passing source check does not complete these live steps.

## Migration and way back

Refresh and review infrastructure#443 before the workstation changes.
Copy the repository from B2 to R2, then run `write-secrets.sh` with
`win11-gpu` running. Run `restore-test.ps1` on Windows against R2.
Keep B2 read-only during seven clean days of hourly R2 backups.
The observation log is `H:\Perforce\logs\backup.log`.

Until separately approved retirement, the old repository is the return path:
point `write-secrets.sh` back at B2. Do not delete any B2 key or bucket, or
close the supplier account, under the credential-design decision.

## Protection gate

Backup immutability remains platform#101. The bucket has no retention lock.
A blanket lock can block restic `forget`, `prune` and lock-file deletion.
Use a tested design before adding retention rules. The protection gate needs
a failed delete/overwrite test with the backup key and a successful restore.
