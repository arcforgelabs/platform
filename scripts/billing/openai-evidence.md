# OpenAI and prepaid usage evidence

These libraries are inactive. No scheduler or live wallet is registered. The tests use local examples and make no paid calls.

## Before a call

The wallet uses verify_prepaid.verify_grant under its reservation lock.
Supply a complete payer_mapping snapshot including retired identities.
The resource is the OpenAI project and public API key ID. Bind the
authenticated account, purchase, key version and remote revision to the
runtime receipt. Verify the grant and its remaining amount at the time of
reservation. The immutable result is evidence, never a spendable balance.
Save it with the reservation and exact source snapshots. Abort the hold
on any exception or stale revision. Recheck the live freeze before dispatch.

The trusted readers must authenticate source revisions and observation
times, enforce the approved project and organisation and verify the current
runtime binding with no fallback. The Stripe projection uses paid credit
principal in AUD cents, excluding tax and the service fee. The Metronome
projection must verify the same prepaid grant and contract, AUD pricing
unit, effective product entitlement and schedule. Convert to AUD 1e-8 units
only after proving the unit. Reject ambiguous grants, unverified promotional
amounts and unknown conversions. Never accept projections from a customer.
The wallet still subtracts outstanding holds and settlements not yet
reflected in the grant, each exactly once. This first version handles one
verified grant, without pooling or automatic rollover.

The production grant reader must include reflectedIds, a list of stable
settlement IDs proven to have reduced this exact balance. An empty list
acknowledges nothing. snapshot_verified(grant, binding, at) must verify
the trusted source and exact grant, account, currency, remaining amount,
observation time, expiration, evidence ID and every reflected ID against
the authenticated ledger. Check transaction amounts and the absence of
reversals. Never treat a successful ingest response as a balance receipt.
Reject stale or rolled-back snapshots and contradictory evidence.

GrantProof.remaining_e8 is the provider balance before local deductions.
A verified zero proves exhaustion and allows final acknowledgement. It
cannot fund a new hold. Missing evidence is unavailable, never zero.
Require cumulative reflected IDs for this grant and exact net reductions.
observed_at and expires are UTC milliseconds. balance_evidence identifies
the same provider observation and reflected_ids is an immutable tuple.
Commit these fields with the reservation. Compare a new observation with
the last accepted one inside the same wallet transaction. An unknown ID,
changed evidence at the same revision or unexplained balance drift must
stop admission for reconciliation.

## After a closed UTC day

Use openai_reconciliation.compare with a private durable SQLite database
and the verified runtime and mapping adapters. The trusted reader checks
every original reservation and independently proves complete key coverage,
including calls outside the local dispatch list. Reject cross-day ambiguity,
provider delays and unresolved reservations. The read_costs callback must
use read-only reporting access at the pinned OpenAI origin with no redirects.
Preserve JSON numeric precision. Reject multiple pages, unrelated buckets,
missing identifiers, unknown currency or incomplete results for review.

The [Costs API](https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/costs)
reports a daily total for the project and API key. A changed report, duplicate
request under another identity or altered evidence must stop reconciliation.
Retain the original signed evidence in the trusted source system. The local
digest alone cannot authenticate a supplier report. An identical replay
returns the previous comparison and never sends usage.

No call price is inferred. The observation has readyToDebit set to false
even for a single call. Never feed this daily comparison into a billing
sender. A separate approved settlement basis, currency conversion, replay
reconciliation and verified live wallet are required before any debit.

## Dedicated text usage reader

Create one supplier_reader.Reports instance per comparison. Bind its
complete_key_day and read_costs methods together. The service supplies a
trusted clock, verified_reporting_token(project) for a usage-only key and
exclusive_text_key(project, key, start, end) backed by the full key history.
No shared, user-owned, management or inference credential is eligible.
A matching count cannot prove exclusivity. Check the key's restricted
scope and dispatch evidence independently.

For one closed UTC day, group completions by project, API key, exact model
and batch status. Compare total input (including cached tokens), cached
input, output and request count to the journal. Refuse missing data, model
aliases, batch, unsupported modalities, pagination and extra usage. Compare
the matching Costs report once, within one minute. Finality remains a
separate check before settlement. Do not turn a mismatch into a new price.

- [OpenAI completion usage](https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/completions)
- [OpenAI Costs](https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/costs)
