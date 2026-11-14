# Legacy Stripe cleanup — Deploy #1266

[Deploy #1266](https://github.com/arcforgelabs/platform/issues/1266) authorizes
archiving ten named legacy products and all their associated prices, deleting
four named coupons and the old gateway webhook, and preserving the eleven
#1238 objects. No other product, customer, subscription, invoice, payment,
promotion-code or API-key operation is admitted. No Tofu state is changed.

## Source and preflight

The source-owned `ansible/roles/gateway-runner/files/stripe-cleanup-1266.json`
records the approved 15 November 2026 Adelaide dashboard inventory for account
`acct_14bXQqG07jWG2NIf`. Targets require exact product/coupon names or endpoint
URL. The protected roots and six protected price IDs are explicit. Duplicate,
overlapping, incomplete or `ready:false` manifests refuse before credential access.

The installed `platform-stripe-cleanup` owner uses the existing main resolver,
private source unpacker and fixed repository; its bytes must match the selected
reviewed main commit. It holds the Stripe target lock, then shared role lock,
and refuses an orphaned transient Stripe apply. Downloaded code never executes.

Preflight checks every target and all eleven protected live identities. Only
the exact three protected products are queried for their price inventories;
these must match the six exact active price IDs. Product names must be Personal
claw, Team server and Arc Forge credits. Only the exact ten legacy products are
queried for cleanup prices. Every inventory explicitly queries both active and
inactive prices with separate cursors and one shared 20-page bound; each price
must match its queried state and independently retrieved product relation.
Inactive legacy prices count toward totals but are never rewritten; any inactive
protected price refuses cleanup.
Wrong-product, protected or repeated IDs and incomplete inventories stop all
writes. No all-products query or name-based discovery occurs.

The existing root-only `apply/stripe.env` restricted live key stays in memory,
never logs, argv, exports or copied files. HTTPS permits only api.stripe.com,
no redirects/caller proxies, bounded responses and no retries. Existing four
resource scopes suffice; the dashboard account is provenance and exact live
object IDs bind the account without fetching account/customer details.

## Operator sequence

After independent source review, required CI and normal merge, install the
reviewed role through the admitted owner and record the installation under
#1266. Inspect relevant consumers and the exact check receipt before apply.
Haven/arc-operator wire forms, including normal admission/detached-job support:

```text
1266 stripe-cleanup-check FULL_REVIEWED_MAIN_SHA
1266 stripe-cleanup-apply FULL_REVIEWED_MAIN_SHA
```

Check is read-only at Stripe; it reports exact kind/ID actions and total/active
product/price counts. Apply archives prices then products using only
`active=false`, then deletes the four coupons and old gateway endpoint.
Existing retired objects are no-op. Every reply and follow-up GET must confirm
the exact effect; final preflight and full protected-object equality precede
completion. Only safe structured receipts are printed, never object payloads.
Source tests do not prove installed admission or provider acceptance; record
actual check/apply results under #1266. Stripe documents
[product archival](https://docs.stripe.com/api/products/update),
[price archival](https://docs.stripe.com/api/prices/update),
[coupon deletion preserving existing discounts](https://docs.stripe.com/api/coupons/delete)
and [endpoint deletion](https://docs.stripe.com/api/webhook_endpoints/delete).

## Uncertain or interrupted apply

Root-only `/var/lib/platform-stripe-cleanup-1266/` durably reserves
`started.json` before any write and records each pending/confirmed kind+ID.
`complete.json` follows full verification only. An interrupted/error/uncertain
apply blocks all later writes across sessions, commits and reboot; check
remains available and reports `reconcile`. Record observed effects under #1266.
There is no reset, clear or resume route: further writes need a separately
reviewed bounded repair, never journal deletion or a blanket retry. A completed
apply can verify no-op only; drift refuses new writes.

## Focused proof

Run `python3 -I ansible/roles/gateway-runner/tests/test-platform-stripe-cleanup.py`,
`python3 -I scripts/gateway/test-operator-client.py`,
`python3 -I scripts/gateway/test-operator-jobs.py` and `git diff --check`.
The cleanup suite uses synthetic HTTPS and a temporary filesystem, covering
scope/protection, complete preflight, source binding, pagination, check/no-op
and lost-success/error no-repeat behavior. It runs in existing checks-roles CI;
required platform/ci-gate and independent review remain.
