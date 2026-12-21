# One prepaid credit rehearsal

## Optional volume rehearsal

Apply billing/volume-sandbox.sql once after the isolation steps below.
An isolated operator can supply `volume` with two distinct Stripe test product
IDs (`product` for the credit price's product, `service` for the fee) and a
reviewed array of `tiers`. No commercial rates ship by default. Each tier
specifies `from` in AUD cents and `feeBps` and `bonusBps` in basis points.
The first point is 500 cents. The fee in cents interpolates between points
to avoid price drops. The final percentage applies beyond the last point.
Bonuses use the whole base purchase at the matched tier. Set bonusBps to zero
for no bonus. Review the cost of bonus grants before enabling them.

The private operator uses `quickCredits` or `parseCreditAmount`, previews
`quoteCredits` with that same schedule and calls `start(amountCents)`.
Keep the configuration unchanged until reconciliation. Stripe Tax applies
to both exclusive lines. A single Metronome grant includes the base amount
and bonus only. The private D1 stores the base in the versioned SKU, the
credit product ID in price_id, the pre-tax subtotal in price_cents and the
grant in commit_cents. Reconcile outstanding reservations before teardown.
The shared Console route stays disconnected. Without volume configuration
the existing fixed A$50 rehearsal still uses `start()`.

## Isolation and operator steps

Source only. Platform 7 owns the separate test deployment. The shared Console,
its database, order sandbox, existing Stripe destinations and provisioning
services must stay disconnected. No live key, customer or migration is needed.

1. Use an approved test account, isolated HTTPS Worker and fresh private D1.
   Apply only migrations/0004_credit_topups.sql and billing/credit-sandbox.sql
   from the worker directory. Pass only this D1 as storage.CHECKOUT_DB. Use a fresh synthetic alias. Never
   import data. Confirm no queues, provisioning access or production bindings.
2. Bind only the public fetch method of creditSandbox to the Worker. Set origin
   to its exact HTTPS origin without a trailing slash. Set accountId to the
   alias, stripeAccount to the Stripe test account, priceId to the tax-exclusive
   A$50 one-time test price and creditProductId to the sandbox prepaid product.
   The sandbox rate card and AUD unit are pinned in the factory.
3. Use a dedicated test secret store for stripeKey (test account, price and
   session reads plus Checkout creation), metronomeSandboxKey (sandbox rate
   card read, customer and contract access), and signingSecret (new test
   destination only). Never paste keys, Checkout links or payloads in logs,
   PRs or chat. Reject unsigned requests before enabling the destination.
4. In Stripe test mode register only /stripe/credits/sandbox for account
   checkout.session.completed, checkout.session.async_payment_succeeded and
   checkout.session.async_payment_failed. Confirm the signing secret is bound.
   Invoke start once from a private operator job. Never expose it over HTTP.
   On an uncertain result inspect the single top-up and Stripe session.
   Keep the row and unique index. Never retry by clearing it.
5. Use Australian test details and a test card. Match session, paid test
   invoice, event, top-up and commit. Expect A$55 including A$5 GST and
   one A$50 prepaid commit without a second invoice. The credits-face-50
   SKU preserves face value even at zero tax. Legacy inclusive packs retain
   their original calculation. Resend the same
   event and verify the same commit ID and balance. Ingest one sandbox
   claw_day with a fresh transaction ID and repeat that ID. At the draft
   A$10.91 rate expect one deduction, A$39.09 left and zero due.
6. Stop on a mismatch. Disable only this test destination, stop the private
   job and unbind the Worker. Expire any open test session. Reconcile any
   pending provider effects by ID before retiring dedicated keys and storage.
   Keep redacted receipts. Disabling delivery does not reverse posted credits.
   Never send retries to the legacy route.
