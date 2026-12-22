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

The wallet must call payer_mapping.resolve_reservation under its reservation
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

Run python3 -B -m unittest discover -s scripts/billing on Linux. Tests use
disposable local data and a synthetic authority. They cannot prove live
permissions, deployment, provider costs or customer deductions.
