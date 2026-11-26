# Draft Deploy: ClawRouter router upgrade to v0.5.0 (#1279, tofu/clawrouter-router)

Not an active record or approval. Run it in the order's journal on the gateway
(docs/gateway-access.md, "The order and the journal") at reviewed merged main.
Replace every uppercase placeholder with observed values before preflight.

### Target
prod-forge-gateway; tofu/bootstrap (one state bucket); tofu/clawrouter-router;
the Cloudflare Worker `clawrouter-edge` (clawrouter.arcforge.au). No box, no
customer host. Access (tofu/clawrouter-access), the custom domain, the queues,
KV, R2 and `clawrouter-private` are unchanged.

### Change
Adopt the hand-made Worker `clawrouter-edge` into OpenTofu with one import
block and upload upstream openclaw/clawrouter release v0.5.0 (commit
608050e4e4dae5ebc93919e0759ffb4bf0664528), built by CI with no secrets. This
is an in-place upgrade (Arc's audit #1276): the Durable Object state stays and
upstream's code migrates its rows on first use. Live is already at migration
tag v5, the last tag of v0.5.0, so no class migration is sent. v0.5.0 brings
the policy budget API (`budgetMode`, `budget-limits`), tenants by policy, and
the audio transcription route. Vars and the admin token hash are kept
(`keep_bindings`).

### Gates before this record opens
1. PR #1261 merged (bundle, stack, wrapper fixes for the v0.5.0 API).
2. DONE (#1279 part B, 14 Nov 2026): the live edge script is byte-identical
   to a build of upstream #269 to #271 (3e31abb to 9a68cf6), which is after
   both the grant attachment boundary and the usage receipt producer
   8c25f81. Queue backlog was 0 in 3 samples. The step 6 queue check stays.
3. Deploy #1196 applied (done 14 Nov 23:28 UTC). The admin token is made in
   step 5, so the snapshot job can read.
4. No other job holds the Cloudflare account's Workers lane.
5. Durable Object classes: release v0.5.0 binds the same 5 classes as live
   (BudgetLedgerObject, UsageLedgerObject, PolicyBindingIndexObject,
   GrantCredentialObject, ContentArchiveCleanupObject) and ends at migration
   tag v5, as live does (#1276 part C; `bundle/upstream-wrangler.toml`). So
   the upload sends no migration. If the step 4 plan or the live tag differs,
   stop: an upload with a missing class migration is refused whole.
6. Key scope: the apply key has Workers Scripts Write only. If the upload is
   refused for a KV, R2 or queue binding, nothing changes (the upload is
   whole); add the read group to platform-stack-setup by pull request.

### How it will be applied
NOT RUN. Run the steps in this order; each step needs the one before it:
1. Arc: `1166 order-state-buckets SHA` makes the
   `arcforge-platform-tfstate-clawrouter-router` bucket through tofu/bootstrap
   (with any other listed bucket still missing). YUBIKEY: approval of its
   1-hour R2 token and of its revoke.
2. Arc: `1196 stack-state-key-clawrouter-router SHA` (prints the SOPS
   ciphertext for a pull request to `secrets/tofu-state/clawrouter-router.sops.yaml`,
   then a role run).
3. Arc: `1196 stack-keys-clawrouter-router SHA`: the plan token (Workers
   Scripts Read) and the apply token (Workers Scripts Write), the gateway's
   address only (register row `clawrouter-router-stack`). YUBIKEY: one
   device approval for the listed steps.
4. Arc: `tofu-plan-clawrouter-router SHA`: exactly 1 to import,
   `clawrouter-edge` updated in place (content hash, assets), no binding
   removed, 0 add, 0 destroy. Any other changed field: stop (README, Plan
   proof).
5. Arc: `1287 clawrouter-rotate-admin-token` (lane yubikey: Samuel's order names
   it), the gateway's admin token with only its hash on the Worker. YUBIKEY:
   one approval for its 1 hour key's mint and revoke. Then Arc:
   `1287 clawrouter-snapshot`, the record of policies, tenants and grants.
   Copy the counts (not the rows) into this record.
6. Read the `clawrouter-usage` queue and its dead-letter queue: backlog 0.
7. Arc: `1118 tofu-apply-clawrouter-router SHA 0 1` (the import with its
   update counts as 1 change; lane yubikey: Samuel's order on this journal
   names it).

### Proof
- `GET /v1/health` (public): version 0.5.0. Release v0.5.0 has no `/health`
  route (it answers `route_not_found`). The new Worker version id is in the
  apply output.
- `1287 clawrouter-snapshot` again: the same policies, tenants and
  grants as step 5.
- ClawSweeper's router calls keep working (its policy and grant unchanged).
- `GET /v1/admin/policies` shows `budgetMode` where set; `PUT
  /v1/admin/policies/<id>/budget-limits` exists (404 for an unknown id, not
  for the route).

### Rollback
None by restore: the grant attachment boundary is forward-only (#1276 part
A). A fault is fixed forward with a fix or a newer release through this
stack.
