# Bootstrap stack

The two R2 buckets that every other stack depends on (GitOps 2, platform#17).
Cloudflare account `fdc03af65091401927c0557d895df743`, location hint `oc`.

| Bucket | Holds | Protection |
|---|---|---|
| `arcforge-platform-tfstate` | OpenTofu state for every stack, key `<stack>/terraform.tfstate` | OpenTofu encrypts each state and plan file (AES-GCM, key from a PBKDF2 passphrase) before upload. Plan keys are read-only. `prevent_destroy`. |
| `arcforge-platform-deploy-log` | One record for each plan, apply, reconcile and bypass, keyed by commit | R2 bucket lock: no record can be deleted or overwritten for 400 days. `prevent_destroy`. |

This stack keeps its own state in the bucket it makes.

## Settings for other stacks

```hcl
backend "s3" {
  bucket = "arcforge-platform-tfstate"
  key    = "<stack>/terraform.tfstate"
  region = "auto"
  endpoints = { s3 = "https://fdc03af65091401927c0557d895df743.r2.cloudflarestorage.com" }
  use_path_style              = true
  skip_credentials_validation = true
  skip_region_validation      = true
  skip_requesting_account_id  = true
  skip_metadata_api_check     = true
  skip_s3_checksum            = true
  use_lockfile                = true
}
```

Copy the `encryption` block and the `state_passphrase` variable from this
stack. With `enforced = true`, OpenTofu refuses to write state or a plan
without encryption.

## Credentials

Names only. Each file is `root:root 0600` on prod-forge-gateway in
`/etc/arcforge/secrets/platform/`. `platform-tofu` reads them
(`ansible/roles/gateway-runner`).

| File | Holds | Cloudflare token |
|---|---|---|
| `plan/bootstrap.env` | `CLOUDFLARE_API_TOKEN`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | `platform-bootstrap-plan`: Workers R2 Storage Read, `--allow-ip 172.105.161.15/32` |
| `apply/bootstrap.env` | the same names | `platform-bootstrap-apply`: Workers R2 Storage Write, `--allow-ip 172.105.161.15/32` |

The S3 keys are the token's id and the SHA-256 of its value (Cloudflare R2
tokens). Mint both tokens with `cf token mint` at the gateway egress and write
them straight into the files; no value passes through a workstation or a
chat.

The state passphrase is `secrets/tofu-state.sops.yaml`, encrypted to Samuel's
YubiKeys and to the gateway (`.sops.yaml`). The gateway decrypts it at job
time with its own age key.

## First run

Order matters. Every live step gets a deploy record issue (docs/tracking.md).
Steps 1 to 3 make no Cloudflare change.

1. Install the runner: `ansible/roles/gateway-runner/README.md`. Its first run
   prints the gateway's age recipient.
2. Pull request: the recipient in `secrets/host-recipients/prod-forge-gateway.txt`,
   and the four placeholders in `.sops.yaml` replaced from
   `secrets/age-recipients/yubikey-*.txt` and that file.
3. Make the state passphrase on the gateway, from a copy of merged main. The
   plain value never leaves the host; only the encrypted file comes back:

   ```bash
   ssh prod-forge-gateway 'cd <copy> && platform-tofu new-state-key' > secrets/tofu-state.sops.yaml
   ```

   Open a pull request with that file, merge it, and run the role again to
   install it.
4. Mint the two Cloudflare tokens at the gateway egress into
   `plan/bootstrap.env` and `apply/bootstrap.env`.
5. First apply, from a root shell on the gateway in a copy of merged main. The
   state bucket does not exist yet, so the first apply uses local state, then
   moves it:

   ```bash
   printf 'terraform {\n  backend "local" {}\n}\n' > tofu/bootstrap/backend_override.tf
   platform-tofu apply tofu/bootstrap
   rm tofu/bootstrap/backend_override.tf
   platform-tofu tofu tofu/bootstrap init -migrate-state -force-copy
   ```

   Check that `bootstrap/terraform.tfstate` is in the bucket, then delete the
   local `terraform.tfstate`. It is encrypted, but it is no longer needed.
6. Open any pull request. The `plan` job must run on the gateway and show
   `No changes.` for `tofu/bootstrap`. That is the gate of platform#17.

## Way back

Nothing depends on these buckets until the next stack moves in. Remove
`prevent_destroy`, then `platform-tofu tofu tofu/bootstrap destroy`. The
deploy-log bucket cannot be emptied until its records are 400 days old; to
delete it sooner, remove the lock rule first (this stack's apply token can).

## Not proven yet

- Whether R2 honours the S3 conditional write that `use_lockfile` needs.
  `platform-tofu` also holds a lock file per stack on the gateway, which is
  enough while the gateway runner is the only writer.
- R2 has no object versioning. A bad state write cannot be rolled back from
  R2; the deploy log will keep a copy of each state after each apply (a later
  step).
