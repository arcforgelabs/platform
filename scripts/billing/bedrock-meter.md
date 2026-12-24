# Shared Bedrock reconciliation

Use one trusted writer for a persistent database. Bind each meter to an
authenticated account from the router policy. Supply its customer, contract,
allowed prepaid commit IDs, rate card, product, metric, currency conversion
and scoped Metronome transport through the server. Never accept these values
from a user message or browser. Each customer and contract can belong to only
one payer. A remapping requires separate operator review.

Reserve before dispatch. The maximum reduces available credit until replaced
by the rated receipt. Release only when dispatch provably never happened.
An ambiguous outcome stays held. Record the verified token counts, model
and router cost, then flush asynchronously. A retry must reuse the original
transaction ID. The writer distinguishes ingestion from reflection. It
matches the original event, customer, metric, amount, invoice usage, applied
credit and remaining prepaid balance before clearing the outstanding amount.

The current reconciler covers a single open draft per contract. If another
charge, a credit adjustment or a closed invoice prevents an exact match,
investigate the pending receipt and account history. Never clear it based
on elapsed time. The charge uses configured token prices. Supplier invoice
reconciliation is separate. The existing OpenAI daily reconciler is unchanged.

## Local verification

Run `node --test scripts/billing/bedrock-meter.test.mjs` for isolated checks.
After installing the combined billing bundle and funding North Shore, run
`sudo bash scripts/support-lab/check-two-accounts --sandbox` from the repo
root in WSL with the preview idle. It briefly stops the billing listener,
provisions Studio with one A$1 sandbox credit on first use, posts a new
synthetic token receipt per account each run, checks cross-account denial,
replays both receipts and compares both Metronome balances. No inference,
Stripe payment or production call is needed. The service resumes on exit.
