# X Forge B2 stack

The Backblaze B2 bucket for X Forge's Perforce backups (a restic repository)
and its data key. Moved here from arcforgelabs/infrastructure
`terraform/xforge-b2` (GitOps 3, platform#18). Merge is the deploy: a merged
pull request is applied by the gateway runner.

| Resource | What it holds |
|---|---|
| `b2_bucket.p4_backup` | Bucket `xforge-p4-backup`, private, hidden versions deleted after one day |
| `b2_application_key.p4_backup` | Key `xforge-p4-backup-restic`: this bucket only, list, read, write and delete files. restic and rclone on the workstation use it. |

The restic key's id and secret are in Bitwarden as `Backblaze | B2
xforge-p4-backup-restic` (infrastructure `scripts/workstation/perforce/README.md`).

## Class: `main`

B2 returns a key's secret only when the key is made, so the provider keeps
`b2_application_key.p4_backup.application_key` in state, and the
`restic_key` output is the same value. Anyone with this stack's state and
passphrase can read, overwrite and delete every Perforce backup. Its plan
keys can also list every key in the B2 account. A pull request's plan runs
that pull request's code with the state, the passphrase and the plan keys, so
this stack is `main`: it is planned only on a push to `main`, and applied by
the apply job of that push. No pull request's code ever gets its passphrase
or keys (gateway-runner README, Which job may plan which stack).

So a pull request here gets no plan of this stack, only `static` (format and
validate). The plan runs after the merge, just before the apply, and the
apply job shows it. Read it in the run.

To make this stack `pull_request` later, take the key out of state: make the
data key outside OpenTofu (for example with `scripts/b2/mint-key` on the
gateway, straight into OpenBao), remove `b2_application_key.p4_backup` with a
`removed` block, and drop the `restic_key` output.

## Credentials

Names only. Each file is `root:root 0600` on prod-forge-gateway in
`/etc/arcforge/secrets/platform/`.

| File | Holds | Made by |
|---|---|---|
| `plan/xforge-b2.env` | `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | `mint-token mint platform-xforge-b2-plan --perm 'Workers R2 Storage Bucket Item Read' --bucket arcforge-platform-tfstate-xforge-b2 --fields s3 ...` |
| | `B2_APPLICATION_KEY_ID`, `B2_APPLICATION_KEY` | B2 key `platform-xforge-b2-plan`: `listBuckets`, `readBuckets`, `readBucketEncryption`, `readBucketRetentions`, `listKeys`. Read only. |
| `apply/xforge-b2.env` | `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | `mint-token mint platform-xforge-b2-apply --perm 'Workers R2 Storage Bucket Item Write' --bucket arcforge-platform-tfstate-xforge-b2 --fields s3 ...` |
| | `B2_APPLICATION_KEY_ID`, `B2_APPLICATION_KEY` | B2 key `platform-xforge-b2-apply`: the plan key's capabilities, and `writeBuckets`, `writeBucketEncryption`, `writeBucketRetentions`, `writeKeys`, `deleteKeys`. No `deleteBuckets`, no file access. |

Both B2 keys are for the whole account: a key that can list or write keys
cannot be limited to one bucket. Neither can read or write a file. **The
apply key can create keys for the whole account**, with any capability it
holds itself, for any bucket. It lives only in `apply/xforge-b2.env`, and only
`apply-merged` on main's head reads it.

Known limit, not changed here: the restic key has `deleteFiles`, and the
bucket has no Object Lock. Whoever holds the restic key, or this stack's
state, can delete every backup. Backup immutability has its own issue.

The B2 web console cannot make a key with `listKeys` or `writeKeys`, so
`scripts/b2/mint-key` makes both keys through the B2 API, on the gateway,
with the admin key that infrastructure `tf.sh` uses today. The admin key comes
from Bitwarden on stdin; it is never in argv, a file or the output. Run it on
the gateway, as root, after `mint-token` has written each file, with the admin
key piped from the workstation's unlocked Bitwarden. Root SSH is closed, so
the first stdin line is the operator account's sudo password, which `sudo -k
-S` reads every time; the rest is the admin key. The call to B2 goes out
from the gateway:

```bash
{ bitwarden-guard get password 'prod-forge-gateway samuel sudo'; echo
  bitwarden-guard get item 'Backblaze | B2 xforge-b2-admin' | jq -r '.login.username, .login.password'; } |
  ssh prod-forge-gateway "sudo -k -S -p '' <copy>/scripts/b2/mint-key mint platform-xforge-b2-plan \
    --cap listBuckets --cap readBuckets --cap readBucketEncryption --cap readBucketRetentions --cap listKeys \
    --env-file /etc/arcforge/secrets/platform/plan/xforge-b2.env"
```

and the same with `mint platform-xforge-b2-apply`, the apply capabilities and
`apply/xforge-b2.env`. Add `--dry-run` first to see the request. After the
gate passes, `mint-key list` shows every key, and the admin key leaves the
workstation: delete it in the B2 console if it is not the account's master
key, and remove the Bitwarden item.

State: bucket `arcforge-platform-tfstate-xforge-b2` (from `state_stacks` in
`tofu/bootstrap`), encrypted with this stack's own passphrase,
`secrets/tofu-state/xforge-b2.sops.yaml`.

## Move the state

The state is now a plain local file, `terraform/xforge-b2/terraform.tfstate`,
in the Linux clone of arcforgelabs/infrastructure on workstation-01. It holds
the restic key's secret. It moves once, from that file to this stack's R2
bucket, encrypted on the way in. The resource addresses and outputs are the
same as in infrastructure, so no `moved` or `import` block is needed. The B2
key cannot be imported without losing its secret from state, so the state
moves as a file, never rebuilt. Nobody reads or prints it.

Before: the bucket exists, the passphrase is merged and installed by the
role, and both key files above are on the gateway. From this point on, do not
run infrastructure `terraform/xforge-b2/tf.sh`.

1. On workstation-01:

   ```bash
   { bitwarden-guard get password 'prod-forge-gateway samuel sudo'; echo; cat ~/repos/infrastructure/terraform/xforge-b2/terraform.tfstate; } |
     ssh prod-forge-gateway "sudo -k -S -p '' sh -c 'install -d -m 0700 -o root -g root /root/state-migration && install -m 0600 -o root -g root /dev/stdin /root/state-migration/xforge-b2.tfstate'"
   ```

2. On the gateway, in a root shell, in a copy of this pull request's head
   commit (or of merged main):

   ```bash
   platform-tofu tofu tofu/xforge-b2 init -input=false -lockfile=readonly
   platform-tofu tofu tofu/xforge-b2 state list            # must print nothing
   platform-tofu tofu tofu/xforge-b2 state push /root/state-migration/xforge-b2.tfstate
   platform-tofu tofu tofu/xforge-b2 state list            # b2_application_key.p4_backup, b2_bucket.p4_backup
   platform-tofu tofu tofu/xforge-b2 plan -input=false -detailed-exitcode
   ```

   The plan must say `No changes.` and exit 0. It shows `restic_key` only as
   `(sensitive value)`.

3. `shred -u /root/state-migration/xforge-b2.tfstate`. Keep the workstation's
   file until the gate passes.

If the plan wants to replace the key or the bucket, stop: do not apply.
Replacing the key breaks restic until Bitwarden has the new one.

## Way back

Until the gate passes, the old stack and its local state stay in
arcforgelabs/infrastructure, unused. To go back: remove `tofu/xforge-b2` from
`APPLY_STACKS` and `PLAN_STACKS_MAIN` and from the role's lists (pull
request), run the role, and use infrastructure `tf.sh` again. After the gate,
the infrastructure pull request deletes the old stack, and the workstation's
state file, which holds the restic key, is shredded.

## Not proven yet

- That the plan key's capabilities are enough for a refresh with no
  spurious diff (`default_server_side_encryption` and
  `file_lock_configuration` need their read capabilities). The first `main`
  plan shows it.
- That the admin key may make keys with these capabilities. B2 refuses a
  capability the making key lacks; `--dry-run` does not check that.
- That the provider's bundled Python program runs in the plan unit's private
  `/tmp`.
