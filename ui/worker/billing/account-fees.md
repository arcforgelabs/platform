# Organisation credit fees (#2380)

Offline candidate only. No route imports this module. The sandbox in
`volume-checkout.ts` still recomputes the old 15% quote with optional bonuses.
Do not reuse that path for these prices.

Split the purchase where lifetime paid face reaches A$100, A$1,000 and
A$100,000. Each portion gets the lowest of its band (30%, 25%, 20%, 15%),
active paid subscription rate and signed rate. Round the cumulative fee
to cents, halves up. Keep each portion in the internal quote only.
With A$90 paid, A$20 buys A$20 credit. Charge A$3 on the first A$10 and
A$2.50 on the next A$10. Total A$25.50 before Stripe Tax. No fee on spending. Keep the A$5 minimum, A$20/50/100
shortcuts and custom amounts from `credit-quote.ts`.

## Evidence needed before connecting Checkout

1. Resolve the authenticated existing account to exactly one verified Stripe
   customer in the correct mode, following `reconcile.ts`. Block conflicting
   mappings, including one customer linked to multiple accounts. Never match
   on email. Verify the [subscription](https://docs.stripe.com/billing/subscriptions/webhooks)
   and paid service period, map eligible price IDs to approved perks, and
   resolve signed terms on the server. Status alone cannot prove payment.
2. Rebuild complete account history from top-ups, exact paid Checkout lines
   and payment IDs. In `../credits.ts` older prices can include tax and the
   sandbox can grant bonuses. Neither price nor commit totals prove face.
   Hold missing or ambiguous history for review. Exclude fees, tax, gifts,
   staff grants, subscription allowances and usage. Compare Stripe cash via
   [Balance reports](https://docs.stripe.com/reports/balance) or
   [Sigma](https://docs.stripe.com/data/query-transactions) by payment and
   charge ID. Keep processor fees separate from customer service fees.
3. Atomically save the frozen quote under a unique top-up/request ID before
   creating [Checkout](https://docs.stripe.com/api/checkout/sessions/create).
   Bind customer, product IDs, session and mode. Use one idempotency key per
   request. Store separate exclusive-tax AUD face and fee lines.
   Use products named “Arc Forge credits” and “Credit purchase fee”.
   Send one combined fee line, omitted when waived. Verify the combined
   amount against the saved quote. Show the same savings explanation in
   Checkout and the [invoice memo](https://docs.stripe.com/invoicing/customize).
   Confirm product names, tax codes and rendered copy in a sandbox before use. Check final
   totals against Stripe limits. Parallel quotes see only settled purchases
   plus their own amount. Retries must reload the saved quote.
4. Verify [webhook signatures](https://docs.stripe.com/webhooks), then
   [retrieve the session](https://docs.stripe.com/checkout/fulfillment?ui=full-page).
   Require complete, paid, matching references, exact quantities and products,
   no discounts or shipping, complete tax and matching totals. Wait for
   delayed success. Enforce unique session and payment IDs across accounts
   and claim settlement once in storage. The pure functions do no locking.
5. Rebuild disjoint cumulative principal allocations from current
   [refunds](https://docs.stripe.com/refunds) and
   [disputes](https://docs.stripe.com/disputes/how-disputes-work).
   Subtract successful refunds and losses. Hold contested face until resolved.
   Restore wins. Review overlaps or unclear allocations before quoting.
   Reconcile any grant correction separately. Never replay the initial grant.
6. Compare the original PREPAID schedule in AUD cents to face, using the
   pinned account, customer, contract, product and credit type. Reuse
   `topup-<id>` for the [contract edit](https://docs.metronome.com/api-reference/contracts/edit-a-contract)
   without an invoice schedule. On timeout or conflict read back and verify
   one exact grant and compare its ID with the stored receipt. The current
   409 lookup in `addCommit` matches by name alone. Hold any mismatch.

Storage, provider reads, refund handling and grant writes remain outside
this offline policy. No account data or provider access is needed for proof.

From `ui` run `pnpm exec vitest run --project worker worker/billing/account-fees.test.ts worker/billing/credit-sandbox.test.ts`.
