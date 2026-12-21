# Organisation billing rehearsal

This adapter implements revision 1 (dd722eae) for a single test organisation.
It cannot switch collectors. The legacy checkout and subscription lifecycle
remain in service. A rehearsal match is evidence for review only.

## Before connecting the test environment

- Access registers the paired 0048 and 24 definitions in migration order.
  Keep the system database in the trusted billing service. The owner route
  uses an account session for daily totals. It cannot read raw event keys.
- Finance verifies the organisation, Stripe test customer, Metronome test
  customer and contract independently. Email and the first checkout order
  are insufficient. Use a separate Stripe test environment and signing secret.
- The release lead supplies BILLING_SHADOW in the form
  `test:<accountId>:<customer>`. A missing setting disables the pilot.
  BILLING_SANDBOX_PORTAL takes a test portal configuration ID restricted to
  payment method updates. BILLING_RATED_USAGE enables reads only when set to
  `enabled` after the database and rated event source are ready.
- Keep the existing subscription webhook separate. A retiring subscription
  must never convey permission to remove a computer, backup or shared agent.

## Handoffs

1. Compare the owner reconciliation with independent provider inventory.
   Uncertain ownership, more than 20 legacy orders or multiple customers
   require assisted review. Never pick a customer from a mixed history.
2. Supply rehearseMigration with the verified test mapping, independent
   inventory and rated intervals, existing paid lines, stopped renewals,
   usage watermark, credits, tax and one proposed Stripe invoice. Repeat
   with the same snapshot and revision. Any changed evidence requires a new
   revision. Requery pending invoices and payment state on every attempt.
3. Give Gateways the stripeSandbox adapter with current placement authority,
   server pricing and entitlement checks. Use quote, accept and verified.
   Mount receiveSandbox(request, billing, ensureJob) on the dedicated POST route.
   Use an unmodified request, the stripeSandbox adapter and an idempotent
   durable job reservation callback. Acknowledge only after persistence.
   An ambiguous handoff returns 503. Retry with the same order key.
   Never enqueue a second job on webhook replay. Retry delivery by order ID.
   Pass the trusted result of Gateways.advance to recordFulfilment. A failed
   job requires review and cannot start another collection.
4. Pass only independently rated UTC token and backup deltas to recordCharge.
   Use stable event IDs for retries, and a distinct ID for a correction.
   Keep estimates and externally covered usage out of this feed. Computer
   costs come from the existing spend ledger.

## Stop conditions

Stop on an ownership conflict, missing inventory, in-flight invoice, payment
reversal, coverage overlap or gap, credit or tax mismatch, or an ambiguous
provider response. Preserve both ledgers and all receipt IDs. Reconcile the
provider state and paid-through dates before considering either collector.
Removing the pilot setting disables the adapters and leaves existing
collection in place. It does not reverse a provider operation.

Provider renewal, rollback, consent and cutover need separate release evidence.
Local database and simulated Stripe checks do not establish those outcomes.

## Provider activation checklist

Use an isolated test Worker and database. Never replace the checkout key on a
running environment. Platform 7 owns registration, bundle and release. Finance
supplies verified identifiers and permissions through the approved secret store.
Keep credentials, raw events and customer details out of review evidence.

| Input                          | Required evidence                                                                                                                                                                                                            |
| ------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| STRIPE_SECRET_KEY              | Restricted test key in the isolated Worker. Read the current account, customer, subscriptions, subscription schedules, invoice items, invoices and lines, invoice payments, intents, charges, refunds and checkout sessions. |
| BILLING_SANDBOX_ACCOUNT        | Independently confirmed Stripe sandbox account ID. The current account must match.                                                                                                                                           |
| BILLING_SANDBOX_WEBHOOK_SECRET | Signing secret for the dedicated sandbox invoice.paid endpoint. Never reuse STRIPE_WEBHOOK_SECRET. Preserve the raw body and Stripe-Signature header.                                                                        |
| BILLING_SHADOW                 | One independently verified test organisation and customer. Confirm the corresponding test Metronome contract, usage watermark and credit balance.                                                                            |
| MigrationEvidence              | Fresh independent resource inventory, paid invoice lines and service boundaries, stop evidence, consent, rated amounts and one proposed invoice. Use an unfinalised preview outside the collection queue.                    |

Run inspectSandbox with the exact immutable snapshot immediately before
rehearseMigration. Continue only on observed for that revision. It reads the
provider without creating a preview, changing customer state or collecting
money. It checks one customer with up to 20 resource lines. Pagination, extra
subscriptions (including history), mismatched prices or quantities, unexpected
renewals, unattached future schedules, pending items and draft, open or uncollectible invoices require
review. The subscription period cross-check cannot prove payment. Finance must
verify captured payments, disputes, refunds, adjustments, tax and credit receipts
separately. Neither adapter approves activation.

Use an independently provisioned test event with account_id, order_id and
quote_revision on the invoice. Check the accepted server quote, customer, price,
currency, captured amount and refund state. Replay the signed delivery and a
different event ID for the same invoice. Retain one payment receipt and one
Gateways job. A repeated test delivery must never initiate a payment request.
Record revision, observation time, expected versus observed totals, receipt
counts and hold reasons in the private release record.

## Rollback rehearsal

1. Pause the dedicated receiver and dispatch. Remove the test pilot setting and
   disable rated reads and the sandbox portal. Keep the legacy endpoint intact.
2. Preserve the account revision, immutable mappings, usage watermark, order,
   invoice, payment and job receipts. Do not clear deduplication keys or replay
   checkout. Inspect an uncertain job by its original operation ID.
3. Compare both provider inventories against the last accepted paid-through
   boundaries. Account for in-flight invoices, credit notes, refunds and late
   events. Quarantine any unexplained difference. Never restart a retired
   renewal automatically or let both collectors cover the same interval.
4. Finance and release must document the single authorised collector for every
   interval and verify the next invoice before resuming. Repeat the read checks
   with fresh evidence. No live switching or customer edits are part of this drill.
