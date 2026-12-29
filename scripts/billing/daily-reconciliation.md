# Dedicated OpenAI daily settlement

The internal entry point is `daily_reconciliation.run(wallet, authority, metric_id)`.
No scheduler, credential binding or customer endpoint is enabled by this module.
Use one protected scheduler for the same persistent SQLite wallet as admission.
Serialize runs and keep the previous usage sender off for this scope.

Run after each UTC midnight and periodically for late confirmations. The scan
uses closed key-days with outstanding calls or outbox work, including days
missed during an outage. It cannot discover usage missing entirely from the
local call journal. Audit supplier keys and unmatched spend separately.
Only a verified, complete report is eligible. The comparison described in
`openai-evidence.md` alone cannot authorize a debit.

## Required dependencies

- `authority.closed_inventory(project, key, start)` supplies authenticated
  historical payer coverage for the complete UTC day. Keep retired identities.
- Wallet readers verify dispatch, complete supplier usage, final OpenAI cost
  and the previously pinned AUD exchange rate. `final_day_verified` and
  `delivery_verified` must verify the exact grant, exclusive sender, effective
  rate and metric, no collection, billing period and remaining grace window.
  A 34-day event search window does not establish that the invoice is open.
- The gateway owns `authority.production_token(role, metric_id)` for the two
  distinct scoped Metronome credentials. Never pass keys to the scheduler.
- `authority.refresh_grant(account, grant_id)` refreshes the same trusted
  reader snapshots outside the wallet lock and returns exactly `True` on
  success. Require authenticated cumulative transaction IDs reflected in
  this observation. Event presence, a matching balance amount and an HTTP
  success alone cannot identify a rated deduction.

## Confirming a deduction

`balance_receipts.BalanceReceipts(delivery, read).confirmed_ids` supplies the
cumulative transaction IDs that manual_funding needs. It is read only and has
no installed caller. It confirms a new debit only if all of these agree:

- the drop since the last wallet checkpoint equals every accepted, unconfirmed event
- each invoice's usage equals the credit applied from this grant on that invoice
- every invoice is in the pinned AUD unit and has a zero total
- no other send for the grant is awaiting a lost reply when the balance falls
- summed usage equals the original credit less the balance just read
- each event still matches at Metronome by ID, customer, amount and metric

A partly posted batch, a lost reply that has not been read back, a void, another
product or another grant stops the read. The hold stays and new admission stops
until a later read agrees. Invoice and balance updates can briefly differ, so a
short refusal after a debit is expected. The grant must have no other sender.
The invoice fields follow the public reference. Verify them once against a real
production reply before relying on this result.

## Single-grant background cycle

`openai_cycle.OpenAICycle(runtime, authority, pin, metric).tick()` joins the
manual grant, the existing ClawRouter allowance protocol and the daily sender.
Run one serial writer on the same persistent SQLite database as enrollment.
Do not run a second sender or share this grant with the lab. The cycle is
library code. No gateway service or Worker deployment is installed here.

The protected host owns the pin, metric, clock, exclusive sender proof, current
and historical inventory, SKU limits, signing and transport credentials.
An approved current_plan returns (job, revision, terms), or None to stop
renewal. The ceiling and request limits must be independently verified inside
allowance_verified. Do not derive those approvals from caller metadata.

Call tick before allowance expiry and after UTC day close. It imports expired
slots and late replies, checks the dedicated key's closed day against OpenAI,
and requires a fresh grant before a new delivery. Reconciliation waits for
invoice, balance and event agreement. A new signed pool reserves its whole
maximum. Each request consumes one slot locally. A second tick cannot extend
an active pool. A used slot with unknown usage remains held across expiry.

Monitor only admission and settlement counts. Investigate held, expired and
unconfirmed results. If authority disappears, stop new installs. Existing
capacity may survive until its signed expiry when closure cannot be verified.
Do not release the backing hold or infer non-use from that expiry.

## Evidence and recovery

Only counters leave the job. Use the protected database to trace the
`daily` proof through `observations`, the aggregate `holds` receipt,
`prepaid_outbox` and the latest verified `balances` checkpoint. Preserve
original signed evidence separately. A new comparison must match the saved
source proof before a queued send or a recovery read.

- `reconciled` counts exact transaction IDs confirmed by the grant checkpoint.
- `awaiting_event` and `awaiting_balance` retain the pending debit. Subsequent
  runs only read the provider for a claimed or accepted event.
- `held` and `expired` require investigation. Check unresolved calls,
  credential scope, grant history, billing period and supplier amendments.
  A permanently missing event after a crash before transmission also needs
  operator reconciliation. Never clear a claim or issue a replacement ID.

Stop the scheduler to suspend settlement. Preserve the wallet and unresolved
holds. Do not restore a second active writer from a backup.

## Dev compute and ClawRouter readback

The optional server-pinned `dev_order` on OpenAICycle is for one dedicated
manual grant and one backup-free dev server. Leave it unset on existing jobs.
Run `publish_dev_wallet(api)` only from the protected serial writer with a
verified runner connection. It refreshes the same grant, publishes a short-lived
owner view and cannot offer or launch a machine. A dashboard read cannot
authorize a request.

The reader checks the final local receipt and verified absence before looking
for a shared AUD compute event. Its transaction ID is the reservation, its UTC
timestamp is the verified absence time to the second and its amount is the
settled AUD E8. This reader never sends a compute event. Before activation,
verify a single approved sender for that event and prove readback against the
live invoice. Never reuse the AI sender for compute.

If only part of a batch posts, keep admission closed. Recheck after the other
charge posts. Escalate a missing event to the writer owner for reconciliation.
Do not resend a charge or release a hold because a timer expired.

## Dev sender and Console sync

Use `OpenAICycle.sync_dev_wallet(api)` on the protected single writer with
the authenticated production RunnerAPI. Run after changes and more often
than the 30-second view expiry. This default path only publishes the view.
No timer, credentials, account enrollment or provider permissions are installed
by this library. Keep `tick()` separate for the daily AI readback.

Only a private, approved job can set `report_compute=True`. The job must
have a verified owner and award, the matching dev order and exclusive sender,
an independently verified server removal and a final settled receipt. The
authority's `compute_delivery_verified(order, resources, receipt, event,
metric, now)` must recheck the open invoice window, entitlement, resource
history (instance, disk and firewall), amount, metric, live approval and
writer identity at dispatch. Check it against protected records only.

Arming creates one empty delivery record in the wallet transaction. Never
backfill a missing record or reset one. The sender stores the exact event
before the single ingest attempt. A lost response, timeout or crash after
claim permits only readback. Escalate an unmatched claim. A submitted or
observed event does not restore funds. Only matched invoice, grant and event
evidence can do that. To disable sends, omit the option and preserve the
database, pending holds, cleanup timer and ongoing reconciliation.
