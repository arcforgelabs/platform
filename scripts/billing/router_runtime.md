# Dedicated Router coordination

This library has no installed job, network client or charge authority. A local
database cannot attest an edge key. Do not connect live traffic until every
runtime path, including environment fallback, enforces the same fence.

## Trust boundaries

Use a single controlled writer with a durable, access-restricted SQLite file.
Retain the database, including its journal, across restarts. Refuse a missing
or rolled-back store on an existing deployment. Provision the initial store
separately. Never restore it independently of the custody and billing records.
A privileged installer holds the outer OpenAI inventory lock. Runtime
callbacks must never reacquire that lock or re-enter a database transaction.
Use bounded timeouts and redact all adapter exceptions before reporting.

Supply Runtime methods to the matching first_credit callbacks. All evidence
readers are server-only dependencies, never client assertions.

- authority.read(account, nonce) returns an authenticated receipt from the
  serving runtime. verify validates issuer, audience, freshness, challenge and
  signature against an independently configured trust root. Bind the response
  to the exact account, provider, revision, freezeId, frozen, drained and
  fallback fields and the complete installed binding. For a first migration
  require a verified legacy identity or verified absence. The runtime must
  attest exclusive use and independently verified provider key ownership.
- authority.freeze_and_drain(account, epoch) must persist that fence across all
  routes, reject new work and wait for admitted work. The local freeze commits
  first. A timeout or unresolved reservation leaves admission blocked.
- authority.replace must check the expected revision and freeze ID atomically
  at the serving runtime, require the frozen state and advance the revision.
  Retain the fence. Never log the credential. The pinned Worker does not yet
  expose this operation. Never substitute a blind replace or a label check.
- A separate release controls resume. ready must freshly check installed
  version, permissions, custody, effective payment and all policy assignments.
  confirm_resume only records a verified resume for the current fence.
  No automatic retry or reset is safe after an uncertain mutation.

## Dispatch and accounting

Use prepaid_wallet.Wallet.reserve(job, revision, quote) as the only admission
path. For AI the wallet calls verify_grant, which calls payer_mapping.resolve_reservation under its reservation
lock with the trusted account, project, key ID and reservedAt // 1000. Save
the returned ownership evidence, customer, contract and grant ID atomically
with the hold. Do not resolve historical holds against a later inventory.
payer independently authenticates the wallet reservation, effective policy,
box ownership, requested model, pricing ceiling, available balance and
cumulative cap. It binds those to the exact payer and key revision. The
per-request ceiling check here is additional. Use globally unique server
request and reservation IDs. The runtime must recheck the active version and
freeze at dispatch. Never retry a provider call after a lost response.

verify_usage authenticates an observation against the original dispatch and
generation. Usage carries no price. An unresolved call remains held until
reconciled. No refund, invoice, replacement payment or usage event is emitted.
The local journal retains identifiers and counts only, without request content.

attributed_day uses payer_mapping.resolve for a closed UTC day, converting
the exact day boundaries from milliseconds to seconds. Ambiguous ownership
or a change during the day requires manual reconciliation. Independently
verify that all calls for the key were captured, reconcile the supplier's
final daily costs and prevent overlap with the existing policy meter.
A daily total does not prove each request's final price.

## Shared prepaid writer

All four services must use this same durable database and exclusive grant.
Only AI uses the dedicated OpenAI binding. For compute, storage and Access
the server supplies exactly account, customer, contract, grantId, purchase
and tenant in job. The tenant is the supplier account. Pass the assignment
revision separately. Bind the resource ID to a Vultr instance, R2 bucket
or Access seat through the complete dated inventory. The trusted reader
resource_active(binding, target, at) must confirm the assignment revision,
account authority and eligibility at that time. The metronome reader takes
service as a keyword and must prove eligibility for that service against
the same grant and cumulative balance evidence across all services.

Wallet.available_e8(job, revision, service, resource) returns only spendable
funds after pending holds and unposted costs. Omit resource for AI. Require
an authenticated account and server-derived binding. This updates the local
checkpoint under the writer lock. Treat exceptions as unavailable, never
zero. A balance read cannot authorize a dispatch. For interval settlement
final_verified must also verify ownership across the whole billed interval.

quote_verified must authenticate the service-specific contract and meter,
the server-issued immutable request and reservation IDs, resource ownership,
exact operation and payload binding, model, price version, interval and
maximum possible debit including conversion. No caller-set price or time.
Require one stable identity per machine-hour, bucket allocation, seat
interval or AI request. A free service needs no paid reservation here.
Amounts are integer hundred-millionths of AUD. AI ceilings are rounded up
in micro USD, including a combined 100,000 per grant per UTC month across
all its policies. Keep tighter policy limits in payer. Reject intervals
crossing a policy boundary and keep each quote within its UTC month.

Use authenticated inventory(at) and grant readers from verify_prepaid.
Take now_ms from the trusted UTC clock. Reject missing history, snapshot
rollback or unexplained changes. Bootstrap only from a reconciled baseline
with no outside writers or missing holds. The grant reader supplies cumulative
reflectedIds since that baseline using reservationId as settlement ID.
Zero-cost final receipts must stay out of reflectedIds.
Only exact acknowledged reductions remove local deductions. A verified
insufficient balance or cap maps to 402. Reject access violations at the
authentication layer. Treat unavailable evidence, lock errors and uncertain
commits as unavailable, never dispatch or release on exception.

reserve only locks funds. Before inference, claim_ai checks the saved quote,
active revision, freeze and expiry again. Under the writer lock it resolves
the current payer, payment and grant again from authenticated snapshots,
checks the original binding and reconciles the balance including this hold
exactly once. The earlier proof, current proof, quote and end of the UTC
reservation day each limit claim expiry. claim_verified must recheck the
current payment, policy, resource, operation and original proof. Use the
returned claim once over authenticated transport. The serving edge still
must atomically reject duplicate IDs, expired claims, stale revisions,
changed freeze epochs and fallback before using the dedicated credential.
Lost claims leave funds held. Never regenerate IDs on retry.

For settle, authenticate must verify the original supplier evidence and
final_verified must match its source ID, payer, interval, immutable price,
actual amount and rounded-up cap usage to that reservation and recorded
usage. A forecast or aggregate alone is insufficient. Unconfirmed,
over-ceiling and contradictory receipts require investigation and a
serving freeze. Never release on timeout. The persisted final receipt is
the only candidate for billing. A separate single writer must validate
and deduplicate it before delivery. There is no sender or activation here.

## Daily OpenAI settlement

For a dedicated key, run daily_fx.pin before admission. The first successful
USD/AUD reference on a UTC day wins. Keep the publication and observation
times with that rate. Reject future or over-four-day-old observations.
Sources are the [Frankfurter blended feed](https://frankfurter.dev/) and
the authenticated organisation Costs report. Supplier settlement and customer
usage use the same stored rate even if the bank charges a different amount.

Use key_day.reserve_openai for daily settlement and Dispatch.send for the
existing single-use claim. Only signed usage and an independently verified
all-in upper bound may tighten a pending hold through update_pending. Include
tools and other charges. Keep the original hold if the amount is unknown.
Never settle the same operation through the individual cost path.

After the UTC day closes, final_day_verified must confirm the final supplier
amount, payment status, payer, exclusive contract and grant, original FX,
approved meter and open billing window. Reject partial days, overlapping
senders and missing usage. close replaces the holds with one pending debit
and one durable event, with no fictional per-call prices. A correction
requires investigation. Freeze disputed scope before any delivery.

delivery_verified must independently check the same facts, compare the exact
event against the supplier proof and exclude any earlier ingestion. Use the
production Ingest only credential for [batch ingestion](https://docs.metronome.com/api-reference/usage/ingest-events).
An uncertain response stays claimed until provider readback. The grant reader
must include the daily transaction ID in reflectedIds only after the matching
debit posts. The HTTP response alone cannot release a hold. The integration
requires a durable single writer and authenticated readers before activation.

## Cancelling an AI hold

Use router_dispatch.Dispatch.reserve then send for one operation. A delayed
result returns through reconcile without sending again. Only an authenticated
edge that permanently consumes the claim may send. This library does not
install that edge or enable paid calls. Metronome remains the balance source.
The local hold covers concurrent requests before deductions appear there.

Only the trusted dispatch owner can call these methods. Use cancel_ai(job,
revision, quote) before claim. The same writer lock serializes cancellation
and claim. After claim use release_ai(job, revision, quote, envelope) only
when the serving edge has permanently barred that claim and a trusted
receipt proves no billable use. The envelope contains requestId, reservationId
and a unique immutable evidence ID. The no_charge_verified(dispatch, envelope)
reader must authenticate that evidence independently against the original
dispatch including the freeze epoch. Absence of a response, elapsed time,
an HTTP error or an unchanging balance never proves non-use.

Both methods return true once and false on identical replay. Both restore
the unused AUD hold and USD cap without sending a credit or a usage event.
Keep the original IDs permanently. An observed call must instead use settle
with a verified final receipt, including when its price is zero. Route any
contradictory observation to investigation and freeze before further use.
Do not run older writers against this database after enabling releases.
Keep this logic server-side. Return only available funds to the dashboard.

Run python3 -B -m unittest discover -s scripts/billing on Linux. Tests use
disposable local data and a synthetic authority. They cannot prove live
permissions, deployment, provider costs or customer deductions.

### Private usable-credit observations

Inside the shared wallet, call `credit_signals.statuses(wallet)` with a
trusted server wallet and complete current inventory. Look up the immutable
account ID with a default of `unknown`. Treat exceptions as unknown for the
whole read. Never return the map to a client. This reads the last unexpired
checkpoint adjusted for local holds. It does not refresh Metronome or
authorize a request. An idle account without fresh proof stays unknown.

For history, read the private SQLite journal with bound parameters:

```sql
SELECT seq, kind, checked, observed, usable
FROM credit_events WHERE account=? AND grant_id=? AND seq>? ORDER BY seq;
```

Resolve the current exclusive grant from verified inventory first. Use
`seq` as a cursor within this database. Times are UTC milliseconds. The
first observation is `available` or `depleted`. Later changes between
zero and positive usable AUD (1e-8 units) record `restored` or `depleted`.
Holds can exhaust usable credit before a charge posts. Replacement grants
start their own history. Expiry and uncertain evidence do not prove zero.
The history is not current state. No action subscribes to it.

Schema installation is additive. Existing balances need a fresh checkpoint.
Deploy and verify the shared wallet separately. A running legacy box meter
or a Console statement does not establish wallet coverage. Compare the full
eligible inventory with current statuses, pending deliveries, exact event
readbacks and reflected debits before reporting coverage. Keep IDs private.

For both current flags, use `credit_signals.signals(wallet).get(account_id)`.
A missing or unknown result is `None`. Otherwise `low` means usable credit
is at most A$5 (500,000,000 wallet units), and `depleted` means exactly zero.
Both are true at zero. No display rounding applies. Current amounts above
zero remain available under the original availability-only interface.

Read the separate threshold history with its own cursor:

```sql
SELECT seq, low, checked, observed, usable
FROM low_credit_events WHERE account=? AND grant_id=? AND seq>? ORDER BY seq;
```

A first verified low observation records 1. Recovery above A$5 records 0.
A later drop records another 1. An upgrade starts this history on the next
fresh observation and does not reconstruct past crossings.

### Read-only coverage for operators

`credit_coverage.coverage(db, readers, authority)` reads an existing wallet
in a single SQLite transaction. Use a private read-only connection with
SQLite 3.39 or later and `sqlite3.Row`. Do not construct a wallet to run a
report. Installation and schema migration belong to the writer.

The trusted server adapter must provide the same clock and complete payer
inventory as admission. Its `authority.eligible_accounts(now)` must supply
an independently verified complete roster of eligible organisations at
that instant, including those without a wallet. It returns a tuple of
immutable account IDs in `accounts`, `complete=True`, and UTC millisecond
`observed` and exclusive `expires` times. Never derive that roster by
enumerating payer or wallet rows. Reject partial or untrusted upstream
reads. An unavailable report proves no counts. Retry if the read crossed
the inventory's one-second observation window.

Only counts leave the reader. Low includes depleted. Unknown includes
missing or stale wallet proof. Other payers are current registry entries
outside the roster. The AI day counters cover the entire local dedicated
OpenAI outbox and its matching key-day holds. Unmatched includes orphaned,
inconsistent and out-of-roster entries. A claimed send may have succeeded.
Accepted does not prove a reflected debit. No counter proves remote
delivery or detects calls missing from the local ledger. Check supplier
usage, exact provider readbacks and reflected deductions separately.

This server function adds no operator permission, scheduler or credential.
The installed gateway needs a verified wallet location and an authoritative
roster adapter before an operator can use this report.
