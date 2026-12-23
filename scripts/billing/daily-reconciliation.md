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
