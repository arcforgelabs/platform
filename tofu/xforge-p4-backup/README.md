# X Forge Perforce backup stack

The Cloudflare R2 bucket for X Forge's Perforce backups (a restic repository)
and its data token. It replaces `tofu/xforge-b2`, so that Backblaze can be
closed (platform#149). Merge is the deploy once the stack is wired into the
runner (Bring-up, step 5).

| Resource | What it holds |
|---|---|
| `cloudflare_r2_bucket.p4_backup` | Bucket `xforge-p4-backup`, location hint `oc`, private. `prevent_destroy`. |
| `cloudflare_account_token.p4_backup` | Token `xforge-p4-backup-restic`: object read and write on this bucket only. restic and rclone on the workstation use its S3 keys. |

| Output | What |
|---|---|
| `restic_repository` | The `RESTIC_REPOSITORY` value for the workstation |
| `restic_access_key_id` | `AWS_ACCESS_KEY_ID`: the token id |
| `restic_secret_access_key` | `AWS_SECRET_ACCESS_KEY`: the SHA-256 of the token value. Sensitive. |

The workstation gets the keys from Bitwarden `Cloudflare | R2
xforge-p4-backup-restic` (infrastructure `scripts/workstation/perforce/README.md`).

## Class: `main`

Cloudflare returns a token's value only when the token is made, so the
provider keeps it in state, and `restic_secret_access_key` is derived from
it. Anyone with this stack's state and passphrase can read, overwrite and
delete every Perforce backup. So this stack is `main`, as `tofu/xforge-b2`
was: planned only on a push to `main`, applied by that push's apply job. A
pull request gets only `static` (format and validate).

Known limit, not changed here: the restic token can delete objects, and the
bucket has no lock. An R2 bucket lock would also block restic's own `forget`,
`prune` and lock-file deletes, so backup immutability stays with platform#101.

## Credentials

Names only. Each file is `root:root 0600` on prod-forge-gateway in
`/etc/arcforge/secrets/platform/`. Mint each with `scripts/cloudflare/mint-token`
and both gateway addresses (tofu/bootstrap/README.md, Credentials).

| File | Token | Permissions |
|---|---|---|
| `plan/xforge-p4-backup.env` | `platform-xforge-p4-backup-plan` | `Workers R2 Storage Bucket Item Read` on `arcforge-platform-tfstate-xforge-p4-backup` (`--fields s3`); `Workers R2 Storage Read` and `Account API Tokens Read` on the account (`--fields cf`) |
| `apply/xforge-p4-backup.env` | `platform-xforge-p4-backup-apply` | `Workers R2 Storage Bucket Item Write` on the state bucket; `Workers R2 Storage Write` and `Account API Tokens Write` on the account |

The planned apply token can make account tokens. Only `apply-merged` on
main's head may read `apply/xforge-p4-backup.env`.

## Bring-up

### Recorded progress and blocker

The [25 October 2026 bring-up record](https://github.com/arcforgelabs/platform/issues/149#issuecomment-6405133831)
reports these results:

- The bootstrap apply created the state buckets for `xforge-p4-backup` and `customers`. Its temporary apply token was revoked.
- The state passphrase file went into [pull request #158](https://github.com/arcforgelabs/platform/pull/158).
- The plan token was placed on the gateway used for that run.
- Cloudflare refused the apply token: `1001 sub-token is not allowed to have permissions to manage other tokens`.

The [29 October handover](https://github.com/arcforgelabs/platform/issues/149#issuecomment-6485528699)
records that this stack was still not applied. Step 4 below is blocked:
the master token cannot mint the required `Account API Tokens Write` permission.
Samuel must choose the token design in #149 before steps 4 and 5 can continue.
Check the current gateway against those records before resuming setup.

### Original plan

1. Merge the pull request that adds this stack and `xforge-p4-backup` to
   `state_stacks`. Nothing applies yet: the stack is not in the runner's lists.
2. Root shell on the gateway, from a copy of merged main:
   `platform-tofu apply tofu/bootstrap` makes `arcforge-platform-tfstate-xforge-p4-backup`.
   Revoke the bootstrap apply token afterwards, as always.
3. `platform-tofu new-state-key tofu/xforge-p4-backup` and commit the printed
   `secrets/tofu-state/xforge-p4-backup.sops.yaml`.
4. Mint the plan and apply tokens (Credentials).
5. Pull request: add `xforge-p4-backup: main` to `platform_plan_stacks` and
   `xforge-p4-backup` to `platform_apply_stacks`
   (`ansible/roles/gateway-runner/defaults/main.yml`), add
   `tofu/xforge-p4-backup` to `PLAN_STACKS_MAIN` and `APPLY_STACKS` in
   `.github/workflows/plan.yml`, with the sops file. Run the role, then merge:
   the push applies the bucket and the token.

## Hand the key to the workstation

Once, after the first apply, from a root shell on the gateway:

```bash
platform-tofu tofu tofu/xforge-p4-backup output -json
```

Put `restic_access_key_id` (username) and `restic_secret_access_key`
(password) into Bitwarden `Cloudflare | R2 xforge-p4-backup-restic`. Then the
workstation copies the restic repository from B2 and switches over
(infrastructure `scripts/workstation/perforce/README.md`, Move to R2).

## Way back

Until platform#149 closes the Backblaze account, the B2 bucket still holds
the whole repository: point `write-secrets.sh` back at B2.
