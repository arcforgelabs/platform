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
   Pass the unmodified signed test event body and signature to receive.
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
