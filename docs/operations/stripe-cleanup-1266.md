# Legacy Stripe cleanup — Deploy #1266

Source owner: `platform-stripe-cleanup`, installed by the gateway-runner role.
Deploy: https://github.com/arcforgelabs/platform/issues/1266.
Samuel authorized the limited route, legacy archives, four coupon deletes and
old endpoint delete. Source support is not installation or live acceptance.

## Scope and prerequisites

- Gateway-only, root through the existing operator route. No new service,
  supplier, key, grant, general shell, arbitrary provider command or Tofu state.
- Parent owns independent review, required CI, publication, merge, role run and
  live effects. First deliverable is local source and focused tests only.
- The checked-in `ansible/roles/gateway-runner/files/stripe-cleanup-1266.json`
  contains the complete approved dashboard manifest from 15 November 2026
  Adelaide: account acct_14bXQqG07jWG2NIf, exactly ten legacy products with
  names, four exact coupon IDs/names and the exact old endpoint ID/URL.
  No target is inferred from a name or an all-products query.
- Every associated price of those ten products is in scope. Root discovers
  complete bounded inventories and independently retrieves every exact price
  to validate its live type, active state and exact product relation before
  any write. Check reports total and active product/price counts.
- Five source-defined protected roots identify the eleven new #1238 objects:
  the three exact new product IDs, own-team coupon ID and console endpoint ID.
  Product names must be exactly Personal claw, Team server and Arc Forge credits
  as a set. Their independently retrieved, complete price inventories must
  match the six exact source-defined `protected_price_ids` extracted from
  the existing #1238 evidence, all active and live. All eleven full objects are kept
  only in memory for post-write equality; no price, name or attribute is guessed.
- Row schema is `{"kind": "product", "id": "prod_…", "expect": {"name": "exact name"}}`.
  Target products/coupons require exact names; endpoint requires exact URL.
  Protected product/coupon rows use empty `expect`: preservation is ID-bound,
  not mutation-bound; product-name set and six-price checks run at preflight.
  No price rows, duplicate or overlapping IDs are allowed. An incomplete or
  `ready:false` manifest refuses before credential access.

## Runtime contract

Wire forms (Haven/arc-operator only):

```text
1266 stripe-cleanup-check FULL_REVIEWED_MAIN_SHA
1266 stripe-cleanup-apply FULL_REVIEWED_MAIN_SHA
```

Both use the existing main resolver and safe source unpacker, fixed repository,
stripe target lock followed by shared gateway-role lock, and fixed installed
owner. The executing owner's bytes must equal that selected main source.
No downloaded program executes as root. Refuse an outstanding transient Stripe
apply even if its original lock holder died.

The root owner reads only the existing `apply/stripe.env` restricted live key
into memory. It never prints/copies it, exports it or passes it in argv. HTTPS
uses only api.stripe.com, no redirects or caller proxies, bounded responses and
no transport retries. Existing Products/Prices/Coupons/Webhook Endpoints rights
suffice: account provenance is dashboard evidence; exact live target and
protected IDs bind the key without fetching Account or customer details.

Before any write: validate all eleven protected live identities, all target
IDs/names/attributes and complete paginated price inventories for only the ten
legacy products. Every discovered price is independently retrieved; wrong
relations, protected/duplicate IDs or incomplete inventory stop everything.
No all-products selection occurs. Check prints proposed kind/ID actions and
total/active product and price counts. Existing retired objects are no-op.

Apply archives prices then products with only `active=false`; deletes only the
manifest coupons and old `https://gateway.arcforge.au/webhooks/stripe` endpoint.
No customer, subscription, invoice, payment, promotion-code or API-key call is
possible. Deleting a coupon does not change existing discounts (Stripe's
[contract](https://docs.stripe.com/api/coupons/delete)). New console endpoint
`https://platform.arcforge.au/webhooks/stripe` and all new objects remain.
Each reply and follow-up GET must confirm the exact effect. Then full preflight
and protected-object equality run again. No object payload is logged or saved.

## Uncertain or interrupted apply

The root-only `/var/lib/platform-stripe-cleanup-1266/` journal fsyncs an exclusive
`started.json` before any provider request, and pending/confirmed kind+ID records
for each effect. `complete.json` is written only after full verification.
Any error, signal or lost reply leaves the one-shot apply blocked across sessions,
commits and reboot. It never repeats a write automatically, even a known failed
request. Check remains available and reports `reconcile`; parent records observed
outcomes under #1266. There is deliberately no reset, clear or resume command:
recovery that requires another write needs a separately reviewed bounded repair,
not journal removal or a blanket retry. After completed cleanup a repeat apply
can only verify no-op; drift refuses new writes.

## Source evidence

Focused proof (synthetic HTTPS and temporary filesystem only):

```sh
python3 -I ansible/roles/gateway-runner/tests/test-platform-stripe-cleanup.py
python3 -I scripts/gateway/test-operator-client.py
python3 -I scripts/gateway/test-operator-jobs.py
git diff --check
```

Proof exercises check/no-op, exact retirement, protected objects, complete
preflight before writes, wrong-product price/name refusal, source mismatch,
not-ready manifest, lost-success/error stop and durable no-repeat behavior.
CI runs the focused owner suite in the existing checks-roles job; required
platform/ci-gate and independent review remain. API documentation corroborates
[archive product](https://docs.stripe.com/api/products/update),
[archive price](https://docs.stripe.com/api/prices/update) and
[endpoint delete](https://docs.stripe.com/api/webhook_endpoints/delete).
Fixtures do not prove installed permissions or provider acceptance. Parent must
review consumers, install reviewed source, rehearse
check/admit and record live result. No live provider call or role install was
performed by this source task.

Local focused evidence at the final source task: cleanup **16 pass**, existing
operator client **22 pass**, detached jobs **17 pass**, batch **31 pass**; Python
compilation and diff whitespace checks passed. Provider, sudo/sshd admission,
role installation, independent review and required remote CI were not run here.
