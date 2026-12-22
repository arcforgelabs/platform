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

wrangler made the Worker by hand in October 2026 (health 0.4.0, migration
tag v5). This stack adopts it with an import block and uploads release
v0.5.0: an in-place upgrade (Arc's audit #1276, build and live source #1279).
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

`patches/` holds our own reviewed changes to upstream source. The build
applies them in name order after checkout, and a patch that does not apply
stops the build. `0001-gpt-6.2-sol.patch` is upstream's GPT-6.2 rows
(198a6d7, daaa24c), which landed after the pinned commit. `0002-model-rows.patch`
adds model rows that upstream does not have yet (Muse Ember, Baseten DeepSeek
V4.1 Flash 1017, Baseten Kimi K3.1 Pro), and the supplier's list price on the Baseten V4.1 Flash
row. A box policy budget is a hard cap, and the router refuses a model with
no price (`pricing_required`), so each row needs its price. To change a
row: edit the provider file in an upstream checkout at the `RELEASE` commit,
write the patch with `git diff`, and take the new artifact. Remove a row from the patch when upstream adds it.

## Vars and secrets

The Worker requires `CLAWROUTER_ACCESS_TEAM_DOMAIN` to equal
`arcforgelabs.cloudflareaccess.com`. Update this binding and the live Worker
together during an [Access team rename](../../docs/runbooks/access-team-rename.md).
The lifecycle check rejects a missing, duplicate, mistyped or stale binding
when OpenTofu refreshes the Worker. Existing bindings are preserved by name
in the check and ignored as a list for updates. If the check fails, stop,
reconcile the single live setting and run a fresh plan. Do not remove the
check or replace the bindings list to clear a mismatch.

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

## Rollback

There is none by restore. Upstream's grant attachment boundary is
forward-only, and an old Worker version over newer Durable Object state can
re-open access or lose charges (#1276 part A). A fault is fixed forward with
a new release or a fix. Before the apply, `platform-clawrouter snapshot`
keeps a record of policies, tenants and grants.
