# First credit and OpenAI key rotation

This library is inactive. It has no installed job, credential reader, public
endpoint or schedule. Never import the test double as a gateway adapter.
An approved worker must supply the following authenticated operations.

## Approved credits

The inactive `approved_credit.Awards` path supports staff, gifts and promotions.
It requires a separate authenticated Staff decision by Samuel for each award.
Pin his immutable subject and issuer on the server. Verify the purpose,
environment, exact organisation ID, Metronome customer, contract, amount in
AUD cents, reason, expiry and unique request ID before sending. Never accept
an email address, client role, chat message or generic login as approval.
Store only the non-secret decision ID. Verify its continued validity from
durable records separately from the short-lived approval session.

Use one private durable SQLite journal in autocommit mode. Keep its unique
decision and request IDs across restarts. The provider adapter must write
one contract-specific CREDIT with SPEND access for the shared AUD product,
using the same request ID for correlation and idempotency. It must reject
collection, overage, auto-recharge, a missing or shared owner, or an
unverified schedule. An uncertain write is read-only recovery by request ID.
Never create another award to repair a lost response.

A null expiry records an entitlement without expiry. The provider's
[contract edit schedule](https://docs.metronome.com/api-reference/contracts/edit-a-contract)
requires an end date. Refuse a no-expiry award unless continuous access can
be verified, including any needed extension of the same schedule item with
no new money. No extension job or Staff-to-provider adapter is installed here.

On this path the existing server funding selector `first_paid` and wallet
reader `purchase` return source `credit`, a stable `award_` reference,
and no Stripe session or paid flag. Both recheck the award journal and the
same grant. Provisioning still requires confirmed eligibility and grant
readback. Reservations still require the current balance, owner, limits
and signed evidence. Keep any existing subscription separate.

## Start from a paid organisation

Re-read the earliest successful credit_topups row for the existing account,
ordered by paid_at then id. Require a paid Stripe live session and confirmed
Metronome commit on the linked credit_accounts customer and contract. Check
refunds, disputes, grant eligibility and ownership from current records. A
signed checkout notification only requests a refresh. Neither signup nor
an unpaid or unmatched row can trigger setup.

first_paid returns a stable snapshot containing account, customer, contract,
grantId, purchase, project, environment, session, currency, cents, verified,
eligible, paid, grantConfirmed, refunded and disputed. exclusive_payer must
check both directions across the complete payer registry, including retired
bindings. Use the approved project ID from gateway configuration. Never accept
an environment, project or account association from a webhook body alone.

## Installation prerequisites

* Install the shared-writer guard first, seed and reconcile every legacy
  account and install the fixed lock inode. guard_installed must verify
  the active writer versions and absence of unguarded fallback writers.
* Create the private tenant directory with root ownership and mode 0700.
  Keep root-only immutable versions apart from the administration credential.
  Store neither in the inventory, payment records, logs or policy labels.
* Use short, bounded synchronous calls. Acquire role and host locks before
  first_credit. No callback may acquire the same grant lock. Disable automatic
  retries for mutations. A durable freeze_and_drain must deny all runtime
  paths including shared fallback and survive restarts until explicit resume.
* name_unused and create_without_key apply to one project. authorize must
  grant only Responses access. issue_restricted must issue an expiring
  project key. Verify the actual effective permissions, holder, expiry, key
  ID and project independently. unused_key_id checks all historical versions.
* attested_revision must authenticate the exact prior tenant, grant, project
  and version. For a legacy account require the approved legacy grant or
  verified absence. Timeout or missing evidence is an error. replace_exclusively
  must atomically enforce expected_revision, bind all of that account's policies
  and disable fallback. installed_exclusively must read back the stored key ID,
  custody version and identity from the actual runtime. A label is insufficient.
* Repeated notifications check the current binding. Rotation requires an
  explicit prior key ID and retains the service account. retire_prior and
  revoked must target only that version after replacement verification.
  A separate controlled resume must check eligibility, current revision,
  account policies, effective permissions and custody again. Active means the
  grant is installed. It does not lift the runtime freeze.

## Recovery

Keep the account frozen on any uncertain result. Use the root-only receipt,
the deterministic service account name, provider key inventory and router
readback to reconcile. Revoke and verify any orphaned key at OpenAI.
Never retry a creation with an unknown result, copy a shared key back, or
rewind a version. Recover with an explicitly reviewed higher version after
reconciliation. Retain evidence and disable the worker before rolling back.
Never remove the shared-writer guard while dedicated accounts exist.
