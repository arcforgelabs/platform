# One recovery boot file

Disabled source only. No command, startup hook or runtime grant is provided.
The reviewed operator loads stage_owner.py and stage_bundle.py from trusted
sources outside the boot payload. No signer, client or ticket belongs in the
repository. The adapter has no caller-supplied host, key path or operation.

## Installation requirements

Pin SOURCE to the installed full main commit and DIGEST to the independently
reviewed payload digest. Provision a fresh persistent root-only directory
at /var/lib/platform-writer-stage with mode 0700 under trusted parents.
Protect it from rollback. Never create an empty replacement after a failure.
Records hold only the source, object identity, attempt nonce and conditional
deletion evidence (ETags and result). A reservation
blocks re-entry even after a verified deletion. Lost access to this directory
requires independent reconciliation.

Bind separate installed components before enabling delivery. No repository
variable, workflow input, private plan or remote client can supply the bindings.
The operator must independently review all components.

* Before issuance the owner writes a unique attempt with source, digest,
  fixed object path and nonce, then syncs the record and its directory.
  AUTHORITY.credentials(attempt) checks the approved scope before
  yielding only separate single-object staging and download sessions through a private context manager.
  Revoke access and verify retirement independently on every outcome. Do not
  use state credentials or release exclusive control on context exit.
  The same nonce must identify issuance, staging, first boot and retirement.
* RETIREMENT.verified(attempt) independently checks provider retirement
  against the exact issuance ledger after the credential context closes,
  even on a failed issuance. Require positive evidence for all credentials
  and fresh custody readback. A missing reply never permits re-entry.
* AUTHORITY.reserve(attempt) atomically commits the one authorized object
  and attempt before upload. AUTHORITY.exclusive(attempt) must attest
  uninterrupted sole writer control for that exact tuple, including across
  crashes. A lease renewed after loss is insufficient. The authority must
  keep the key reserved through ticket expiry and independent reconciliation.
* Perform one signed create-only PUT. Verify the returned ETag against a GET
  of the exact nonce and payload. Under continuous custody, persist probe
  with the original ETag and one different valid ETag before sending one
  signed If-Match DELETE with that different value. Only HTTP 412 followed
  by the exact original bytes, nonce and ETag permits a durable qualified
  record. Only then may the operator sign a ticket or open a plan.
  If R2 ignores the condition it may delete the approved boot file.
  A missing reply, changed readback or other status requires reconciliation.
  Do not create another file, repeat the request or try a matching deletion.
  Keep the reservation and retire staging credentials on every outcome.
* PRIVATE_PLAN(attempt, ticket) receives only the one in-memory delivery
  ticket. It must verify the digest, exact encrypted plan, Staff approval,
  cost decision, freshness, current custody and private first-boot receipt.
  Plan-only work must never call this adapter.
* AUTHORITY.boot_verified(attempt) independently checks the installed digest,
  host, private address, firewall and first-boot receipt for that attempt.
  AUTHORITY.absent(attempt) independently confirms object absence. Both
  checks must return literal True. Neither confirms credential retirement.

After qualification, recheck ownership, bytes and the original ETag before
persisting deleting and attempting one signed DELETE with the matching ETag.
Require HTTP 204, an absent object, independent confirmation of absence
and denial of any issued signed URL. Never fall back to unconditional DELETE.
A failed or refused plan may still leave a verified absence record. Missing
proof, ownership loss or uncertain status requires reconciliation without
re-running delivery. Never undo an uncertain host purchase automatically.

From this directory run python3 -B test-stage-owner.py and
python3 -B test-stage-bundle.py for focused offline checks. These checks
simulate storage and external authority. They cannot establish live isolation,
provider behavior, real first boot or cleanup.
