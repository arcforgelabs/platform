# Shared Console wallet

Publish the existing ledger through the authenticated runner and the existing
Console billing records (D1 0048 or PG 24). Apply the one-time account display
table (D1 0057 or PG 33) before releasing the Worker. Only the read-only D1
manifest check is extended. The installed migration authority stays at 0055. No per-customer binding, database,
box, order, purchase or payment is needed. The single-order pilot remains separate.
Do not overlap either pilot with a shared wallet.

## Configure one account

Verify the immutable account and wallet ID in the protected payer registry.
A Staff administrator reads GET /api/staff/accounts/:id/wallet and uses fresh
step-up for PUT /api/staff/high/accounts/:id/wallet. Send only accountId,
walletId (assigned UUID v4), revision (start at 1, then increment), enabled
(boolean) and monthlyLimitE8 (null or a nonnegative integer in AUD E8).
The limit is recorded only. It does not enforce spending. Never rely on it
for cost control. The wallet service retains all spending authority.

The existing billing transaction saves settings and history together.
Keys are JSON arrays beginning with "wallet", 1, then "history", account ID
and revision. A disabled account can receive a corrected assignment at the
next revision. The old wallet stays reserved to its original account.
After an uncertain write, read settings before retrying. Disable with a new
revision to roll back display. Holds, settlement and history remain intact.

## Private publisher

The protected host supplies the existing RunnerAPI, trusted readers and a
query-only connection to the existing writer journal. Never open an empty
ledger for this job. Supply eligible_accounts(now) as for credit_coverage and
wallet_assignment(account, now) as a verified shared_wallet.Assignment from
the independent payer registry. Do not derive that mapping from Console.
Run shared_wallet.serve with a stop event and an aggregate report callback.
It checks every eligible account every sweep and waits up to ten seconds
between sweeps. For a serial writer integration, daily_reconciliation.run
also accepts console for one post-reconciliation sweep. Use a single publisher.
Daily reconciliation alone cannot keep snapshots fresh.

No scheduler, grant, customer record or live enablement is installed by this
change. Before activation verify the writer, complete roster, grant refresh,
exclusive reporting, clock, service authentication and measured refresh latency.
Require repeated fresh owner reads within the lesser of 30 seconds and the
actual evidence lifetime, plus denial to another account, expiry and recovery.
Report unknown and failed separately. Missing evidence never implies zero.
For long histories retain 128 UTC days with older totals. Requests spanning
missing detail return unavailable. A publication receipt proves cache storage
only. Verify provider events, final debits and invoice independently.
