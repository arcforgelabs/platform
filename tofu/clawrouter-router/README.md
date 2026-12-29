# ClawRouter router stack

The ClawRouter edge Worker `clawrouter-edge` at `clawrouter.arcforge.au`: the
one shared model router for every account, customers and the team console
(Deploy draft `docs/deploy-drafts/clawrouter-activation/record.md`).

```text
box or console (proxy key clawrouter-live-...)
  -> Cloudflare Access (tofu/clawrouter-access, staff gateway token for admin)
  -> Worker clawrouter-edge (this stack, upstream release in bundle/RELEASE)
  -> Durable Objects: policies and keys, grants, budgets, usage
  -> model provider (scoped grant per policy or tenant)
```

Wrangler created the Worker in October 2026 (health 0.4.0, migration
tag v5). The original adoption targeted v0.5.0 (#1276, #1279).
The current bundle targets upstream main at `2572a527` on that same Worker.
A clean start on the same Worker is not possible: its Durable Object state
stays.

| Resource | What it is |
|---|---|
| `cloudflare_workers_script.edge` | `clawrouter-edge`: `bundle/index.js`, the admin dashboard in `bundle/assets/` (Worker first), the live bindings and vars as they are, the 30 s CPU limit, no migration. |

Not in this stack, and unchanged by it: the custom domain, the usage queue
consumer and its dead-letter queue, the `workers.dev` address, the KV
namespace `clawrouter-policy`, the R2 bucket `clawrouter-content`, and
`clawrouter-private`. Their ids are in #1276 part C.

## Bundle

`bundle/` is the artifact `clawrouter-edge-bundle` of the CI job
`ClawRouter bundle` (`.github/workflows/clawrouter-bundle.yml`). It builds
upstream at the commit in `RELEASE` on a GitHub-hosted runner with no
secrets, and on every change proves that `bundle/` is that build. Outside
source never builds on the gateway or a workstation with keys. To move to a
new release: change `tag` and `commit` in `RELEASE`, take the artifact of the
failing check, commit it, and read the upstream migrations first.

The release is pinned to upstream main at `2572a527`. The build compiles the provider
snapshot and admin assets, then bundles `worker/index.ts` with the bundler
from the locked Wrangler dependency. It retains the five existing Durable
Object exports. The upstream example configuration in the artifact is for
review only. Never deploy it directly. Its separate Large HTTP runtime,
container, two extra classes and v6 migration are outside this stack.
The Worker-only patch keeps the internal runtime endpoint closed and uses
normal ingress without a pool. Keep existing request limits.

GPT-6.2 is now upstream. The Baseten and Meta pricing overlay still applies.
Before updating the release, verify the tag or main ancestry, update both the build
guard and RELEASE, review every patch and check the object exports. Fetch
only the hosted build artifact and verify SHA256SUMS. Require a matching
second build and review the live plan separately before activation.

### Customer and service records

Group customer policies by verified tenant and then by stable box ID.
The policy is `box_<box>`, its credential is `box_<box>_key`, and the tenant
is the paying account. Never infer the payer from a name, a shared supplier
key or the default tenant. Keep internal automation and canaries separate
from customer reporting. Give each test a named owner and retirement date.
Investigate unknown owners before revocation. Zero displayed cost alone
does not prove inactivity.

On retirement, keep the account, usage history and sibling box access.
Reconcile the disabled policy and revoked credential against the removal
record before closing it. For older manual removals check both records.
Do not reuse retired IDs or include them in provisioning and payment retries.

## Vars and secrets

The Worker requires `CLAWROUTER_ACCESS_TEAM_DOMAIN` to equal
`arcforgelabs.cloudflareaccess.com`. Update this binding and the live Worker
together during an [Access team rename](../../docs/runbooks/access-team-rename.md).
The lifecycle check rejects a missing, duplicate, mistyped or stale binding
when OpenTofu refreshes the Worker. Existing bindings are preserved by name
in the check and ignored as a list for updates. If the check fails, stop,
reconcile the single live setting and run a fresh plan. Do not remove the
check or replace the bindings list to clear a mismatch.

Keep refresh enabled. Cloudflare provider 5.30.0 reads changes to existing
plaintext bindings from the API. Version 5.27.0 could keep the old team
domain in state after a dashboard rename. If the live value is already
correct, check the provider lock and refresh settings before any edits.

The admin token hash `CLAWROUTER_ADMIN_TOKEN_SHA256` and the other vars
(`CLAWROUTER_ACCESS_AUD`, admin emails, default tenant, content
retention, deploy env) were set by hand. `keep_bindings` keeps them on each
upload, as upstream's `keep_vars = true` does. The audience tag must stay the
tag of the Access app in `tofu/clawrouter-access`. Moving the vars into this
stack is a follow-up.

## Plan proof

An import block cannot run under `tofu test`'s mock provider, so CI runs
`tofu validate` only and the gateway plan is the proof. Before any apply the
plan must show exactly: 1 to import, `clawrouter-edge` updated in place (new
content hash and assets), no change to `bindings` or `limits`, and nothing
to destroy. Computed fields may show `(known after apply)`: `annotations`,
`etag`, `migration_tag`, `modified_on`, `startup_time_ms`, `handlers` and
the like. A value that goes from set to null or to another value, on a
field this file does not set (placement, tail consumers, observability),
means the live Worker has a setting the stack does not know: stop and add
it to `main.tf` first.

The first plan (Deploy #1287 part D, 15 Nov 2026) found two such things,
now in `main.tf`: the hand-set 30 s CPU limit, and a `bindings` list that
diffed by position against the imported one (other order, hand-set vars
in it). The upload now sends the bindings in state (`ignore_changes`), so
it keeps every live binding and var.

## Usage history

The [usage ledger](https://github.com/openclaw/clawrouter/blob/2572a527bde4b06fff48be66e2844b3de4f90b06/docs/personal-usage-reporting.md)
folds individual records older than 24 hours into 15-minute totals. Reports
cover 30 days. Verify daily per-policy costs across the transition before
sending deltas. Never reset the meter checkpoint. Keep existing accounts,
grants and policies. The snapshot cannot recover individual usage rows.
A pre-transition Worker can miss compacted usage and duplicate receipts.

## Rollback

There is none by restore. Upstream's grant attachment boundary is
forward-only, and an old Worker version over newer Durable Object state can
re-open access or lose charges (#1276 part A). A fault is fixed forward with
a new release or a fix. Before the apply, `platform-clawrouter snapshot`
keeps a record of policies, tenants and grants.

## Workspace Console roles

Patch 0004 reads clawrouter_roles from the verified Access application JWT. Only clawrouter-admins grants Workspace administration. Require the existing signed staff_username marker for the private Staff email rules during migration. Confirm both claim shapes before deployment. Keep the previous bundle ready and follow tofu/clawrouter-access/README.md for attachment and withdrawal.
