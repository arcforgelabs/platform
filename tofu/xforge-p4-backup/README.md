# X Forge Perforce backup stack

The Cloudflare R2 bucket for X Forge's Perforce backups (a restic repository)
and its data token. The former B2 stack was retired on 10 November 2026.
This source is not proof of a completed backup migration. See
[B2 retirement](../../docs/operations/b2-retirement.md). Merge does not deploy.
Each deployment is an explicit
[manual gateway cut](../../docs/gateway-access.md#manual-deployment-cuts)
from selected reviewed main source, with a named target and a Deploy record.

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
delete every Perforce backup. So this stack is `main`: planned only on a push to `main`,
never deployed by that push. Each apply requires an explicit operator cut.
A pull request gets only `static` (format and validate).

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

The apply token can make account tokens. It lives only in
`apply/xforge-p4-backup.env`, read for the explicit operator apply. A PR
plan never gets it; retain the manual source/admission limits in the gateway
runbook.

## Bring-up

1. Merge the pull request that adds this stack and `xforge-p4-backup` to
   `state_stacks`. Nothing applies yet: the stack is not in the runner's lists.
2. Root shell on the gateway, from a copy of merged main:
   `platform-tofu apply tofu/bootstrap` makes `arcforge-platform-tfstate-xforge-p4-backup`.
   Revoke the bootstrap apply token afterwards, as always.
3. `platform-tofu new-state-key tofu/xforge-p4-backup` and commit the printed
   `secrets/tofu-state/xforge-p4-backup.sops.yaml`.
4. Mint the plan and apply tokens (Credentials).
5. Pull request: add `xforge-p4-backup: main` to `platform_plan_stacks`
   (`ansible/roles/gateway-runner/defaults/main.yml`) and
   `tofu/xforge-p4-backup` to `PLAN_STACKS_MAIN` in
   `.github/workflows/plan.yml`, with the sops file, for read-only plans.
   After review, required checks and merge, install the selected gateway-role
   source through its existing explicit operator route. Separately cut
   `sudo -n platform-tofu apply tofu/xforge-p4-backup` from selected reviewed
   main source with a Deploy record, plan confirmation and post-apply
   verification. Neither the merge nor the plan applies the bucket or token.

## Hand the key to the workstation

Once, after the first apply, from a root shell on the gateway:

```bash
platform-tofu tofu tofu/xforge-p4-backup output -json
```

Put `restic_access_key_id` (username) and `restic_secret_access_key`
(password) into Bitwarden `Cloudflare | R2 xforge-p4-backup-restic`. Then the
workstation uses the admitted backup setup. No legacy-provider copy is part
of this runbook. Backup coverage and restore acceptance need separate proof.

## Way back

No current B2 restore source is verified. Do not restore the retired B2
stack or infer backup coverage from its historical records.
