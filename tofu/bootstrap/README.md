# Bootstrap stack

The R2 buckets that every other stack depends on (GitOps 2).
Cloudflare account `fdc03af65091401927c0557d895df743`, location hint `oc`.

| Bucket | Holds | Protection |
|---|---|---|
| `arcforge-platform-tfstate-<stack>`, one per entry in `state_stacks` | That stack's OpenTofu state, key `terraform.tfstate` | OpenTofu encrypts each state and plan file (AES-GCM, key from that stack's own PBKDF2 passphrase) before upload. Each plan token reads one bucket only. `prevent_destroy`. |
| `arcforge-website` | The arcforge.au site's build output (`tofu/website`). Here for the same reason as `arcforge-docs`. | None: any website push fills it again. Leads are in D1. |
| `arcforge-docs` | The docs site's build output (`tofu/docs-site`). Here because making a bucket needs an account-wide R2 right, which no key that stays on the gateway may hold. | None: any docs push fills it again. |
| `arcforge-platform-deploy-log` | One record for each plan, apply, reconcile and bypass, keyed by commit | R2 bucket lock: no record can be deleted or overwritten for 400 days while the rule stands. `prevent_destroy` on the bucket and on the lock. |
| `arcforge-platform-gateway-state-recovery` | Encrypted gateway state copies and their receipts | Private bucket with a whole-bucket 400-day lock and `prevent_destroy` on both resources. Writer and recovery reader use separate bucket-scoped object permissions. |
| `arcforge-edge-logs` | Cloudflare edge logs that Logpush writes for Wazuh (`tofu/edge-logs`, #191). Here for the same reason as `arcforge-docs`. | None. A lifecycle rule deletes each object after 30 days; Wazuh keeps its own copy. |
| `arcforge-openbao-snapshots` | OpenBao Raft snapshots, hourly, `<host>/YYYY/MM/DD/` (`ansible/roles/openbao`, #193) | R2 bucket lock: 35 days. `prevent_destroy` on the bucket and on the lock. Written by the OpenBao host's R2 writer key (object write on this bucket only) |
| `arcforge-tailnet-logs` | Tailscale network flow logs, streamed (#194) | R2 bucket lock: 365 days. `prevent_destroy` on the bucket and on the lock. Written by a stream token with object write on this bucket only |
| `arcforge-keycloak-backups` | Customer Keycloak nightly encrypted `pg_dump` (prod-keycloak, #171) | R2 bucket lock: 35 days. `prevent_destroy` on the bucket and on the lock. Written by a key with object write on this bucket only, kept in OpenBao at `secret/keycloak-customer/r2-backup` (kv-v2 mount `secret/`) |
| `arcforge-console-pg-backups` | The console database's nightly encrypted copy (#1909, `ui/worker/pg/backup.ts`) | R2 bucket lock: 35 days; then deleted after 40 days (the copies hold customer rows). `prevent_destroy` on the bucket and on the lock. No writer key: the console Worker writes it through its binding (`tofu/console` `console_pg_backups`) |

This stack keeps its own state in `arcforge-platform-tfstate-bootstrap`.

### Gateway state recovery archive

The separate archive change is create-only. Before approval, the full
refreshed bootstrap plan must show exactly two creates, for
`cloudflare_r2_bucket.gateway_state_recovery` and
`cloudflare_r2_bucket_lock.gateway_state_recovery`, with no other changes
or deletes. Stop for unrelated drift or pending bootstrap changes. Keep the
archive outside the generic rollback below and preserve its retention rule
and retained objects. Verify private access and arrange the separately
scoped credentials before enabling
[state receipt capture](../prod-forge-gateway/README.md#state-change-receipts).

## Why one bucket and one passphrase per stack

A plan runs code from a pull request, with network access. If every stack
shared one passphrase and one account-wide read token, any plan could
download and decrypt every stack's state. So:

- Each stack has its own passphrase, `secrets/tofu-state/<stack>.sops.yaml`.
  `platform-tofu` decrypts only the planned stack's file.
- Each stack has its own state bucket. A Cloudflare token can be limited to
  one bucket but not to a prefix inside one, so the bucket is the boundary.
  Each stack's plan S3 keys can read its own bucket and nothing else.

The bootstrap stack's plan holds no Cloudflare API key at all. It plans with
`PLAN_REFRESH=false`: it compares the code with its state and does not read
the buckets' settings, because reading them needs account-wide R2 read, and
a pull request's plan runs that pull request's code with its plan keys.
So a pull request's plan of this stack does not show drift
made outside OpenTofu. The nightly drift check (GitOps 5) and
every apply refresh with the apply key from a root shell.

## Add a stack

1. Add the stack name to `state_stacks` (pull request; apply as below).
2. `platform-tofu new-state-key tofu/<stack>` on the gateway for its passphrase.
3. Mint its plan and apply tokens for its bucket only.
4. Plan it on the gateway: `sudo -n platform-tofu plan tofu/<stack>`. An
   operator plans only reviewed code: a plan runs the checkout's code with
   the stack's passphrase and plan keys. Better still, keep any secret out of
   state and read it from OpenBao at apply time.

Its backend block:

```hcl
backend "s3" {
  bucket = "arcforge-platform-tfstate-<stack>"
  key    = "terraform.tfstate"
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

### Gatewayless runner canary

The gatewayless runner canary uses
`arcforge-platform-tfstate-runner-canary` for its encrypted per-box state
and lock. Keep the pilot writer on an object credential for this bucket
only. Issue its encryption input separately from the customers state.
For this bucket, use the installed `platform-order-setup
runner-canary-state-bucket FULL_MAIN_SHA` from Samuel's enrolled
gateway SSH session. Record the exact source and approval in the Deploy.
The command requests private Staff approval to mint a temporary R2 token.
It saves and checks a plan fixed to this bucket in shared bootstrap state,
applies the checked plan if it contains the one allowed create, then checks
for an empty follow-up plan and requests token revocation. Writer admission,
bucket object credentials and the one-box apply have their own approvals.

The independent writer initializes the customers stack in a clean
execution directory with
`-backend-config=runner-canary.s3.tfbackend` and selects the reviewed
`box-<id>` workspace before planning. The lock must be in the same
pilot bucket at the workspace state key plus `.tflock`. Plan, recovery and
cleanup use the same backend and workspace.

After deleting the test box, verify the pilot state contains no resources
and revoke the writer's access. Removing the protected bucket itself
requires a separately reviewed retirement after state reconciliation.

## Credentials

Names only. Each file is `root:root 0600` on prod-forge-gateway in
`/etc/arcforge/secrets/platform/`. `platform-tofu` reads them
(`ansible/roles/gateway-runner`). Mint every token at the gateway egress,
limited to the gateway's public address, and write it straight into its
file; no value passes through a workstation or a chat. The S3 keys are the
token's id and the SHA-256 of its value (Cloudflare R2 tokens).

Allow the rebuilt gateway's public IPv4 as code defines it
(`tofu/oce-canary` `operator_ip_ranges`): `--allow-ip 194.195.127.214/32`.
The destroyed Linode 95292482 address must not appear. This
repo does not pin a public IPv6 for the rebuilt host. Linode still assigns
one by default, and outbound is open (`tofu/prod-forge-gateway`), so if the
gateway reaches Cloudflare over IPv6, also pass `--allow-ip <host
IPv6>/128` from an address read on that host (or force and verify IPv4
egress first). If the gateway's addresses change, mint the tokens again.

| File | Holds | Token |
|---|---|---|
| `plan/bootstrap.env` | `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `PLAN_REFRESH=false`. No `CLOUDFLARE_API_TOKEN`. | `platform-bootstrap-plan`: Workers R2 Storage Bucket Item Read, `--bucket arcforge-platform-tfstate-bootstrap` only (see above) |
| `apply/bootstrap.env` | `CLOUDFLARE_API_TOKEN`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | `platform-bootstrap-apply`: Workers R2 Storage Write, `--ttl 1d`. **Revoke it after each apply** (`cf token revoke platform-bootstrap-apply`) and delete the file. Any token with R2 write on the account can remove the deploy-log lock, so none stays alive. |
| `plan/<stack>.env`, other stacks | `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` for its state, plus that stack's provider keys | Workers R2 Storage Bucket Item Read, `--bucket arcforge-platform-tfstate-<stack>` |
| `apply/<stack>.env`, other stacks | the same, write | Workers R2 Storage Bucket Item Write, same bucket |
| deploy-log writer (a later step) | | Workers R2 Storage Bucket Item Write, `--bucket arcforge-platform-deploy-log` only: object read and write, no bucket settings, so it cannot remove the lock |

The state passphrases fall under the `secrets/` rule in `.sops.yaml`: the
gateway's SOPS key and Samuel's keys. The gateway decrypts one at job time
with `/etc/arcforge/secrets/sops/platform.agekey`.

`scripts/openbao/gateway-bootstrap.sh` also keeps one shared
passphrase, `secrets/tofu/state-passphrase.sops.yaml`, for the OpenBao stack's
local state. When that stack moves to R2, it gets its own bucket and its own
passphrase here, like every other stack.

## First run

Order matters. Every live step goes in a journal on the gateway (docs/tracking.md).
Steps 1 to 3 make no Cloudflare change.

1. The gateway's SOPS key and the real recipients in `.sops.yaml`: the
   OpenBao bootstrap and the YubiKey setup do this.
   `new-state-key` stops while any `REPLACE_ME_` is left. State keys never
   go to the paper key: it is for the OpenBao recovery kit only.
2. Run the gateway role: `ansible/roles/gateway-runner/README.md`.
3. Make the bootstrap stack's state passphrase on the gateway, from a copy of
   merged main. The plain value never leaves the host; only the encrypted
   file comes back:

   ```bash
   ssh prod-forge-gateway 'cd <copy> && platform-tofu new-state-key tofu/bootstrap' > secrets/tofu-state/bootstrap.sops.yaml
   ```

   Open a pull request with that file, merge it, and run the role again to
   install it.
4. Mint `platform-bootstrap-plan` and `platform-bootstrap-apply` at the
   gateway egress into `plan/bootstrap.env` and `apply/bootstrap.env`.
5. First apply (done once; the state bucket is live and the other stacks
   keep their state in it). The state bucket does not exist yet, so the first apply uses local
   state, then moves it. It ran from a root shell on the gateway, in a copy of
   merged main:

   ```bash
   printf 'terraform {\n  backend "local" {}\n}\n' > tofu/bootstrap/backend_override.tf
   platform-tofu apply tofu/bootstrap
   rm tofu/bootstrap/backend_override.tf
   platform-tofu tofu tofu/bootstrap init -migrate-state -force-copy
   ```

   Check that `terraform.tfstate` is in `arcforge-platform-tfstate-bootstrap`,
   then delete the local `terraform.tfstate`.

   **Known hold (#1306 step 1b):** this recipe no longer works as written.
   `platform-tofu apply tofu/bootstrap <main commit>` runs that commit of
   main from GitHub, not the checkout, so it never sees
   `backend_override.tf`. Do not try to get around that. A rebuild of the
   state bucket from nothing needs its own reviewed route first (a root job
   in the gateway-runner role, as every other root job), with a Deploy
   record. Every later apply of this stack is the plain
   `sudo -n platform-tofu apply tofu/bootstrap <main commit>`.
6. Revoke `platform-bootstrap-apply` and delete `apply/bootstrap.env`. The fixed job
   `platform-order-setup bootstrap-apply-revoke <main SHA>` (Arc: `1212
   bootstrap-apply-revoke SHA`, named go, one approval or a key window entry)
   does both. A dead token left in that file stops every `mint-token rotate`.
7. Open any pull request. The `plan` job must run on the gateway and show
   `No changes.` for `tofu/bootstrap`. That is the gate of the bootstrap step.

## Way back

Nothing depends on these buckets until the next stack moves in. Remove
`prevent_destroy`, then `platform-tofu tofu tofu/bootstrap destroy` with a
fresh apply token. The deploy-log bucket cannot be emptied until its records
are 400 days old; to delete it sooner, remove the lock rule first.

## Not proven yet

- Whether R2 honours the S3 conditional write that `use_lockfile` needs.
  `platform-tofu` also holds a lock file per stack on the gateway, which is
  enough while the gateway is the only writer.
- Whether a bucket-scoped `Workers R2 Storage Bucket Item Read` token's S3
  keys can do everything `tofu init` and `plan` need on the state bucket.
- R2 has no object versioning. A bad state write cannot be rolled back from
  R2; the deploy log will keep a copy of each state after each apply (a later
  step).
