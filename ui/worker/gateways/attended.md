# Attended support sessions

Run the example from the Console directory with the locked dependencies installed.

```sh
pnpm exec vitest run --project worker worker/gateways/attended.test.ts
```

The example runs a gateway against SQLite and a simulated terminal. It never connects to a customer machine.

## Service boundary

Create `persistentAttendedGateway` inside the authenticated backend. Bind it to the uncached system pool, the account and the authenticated staff subject. The operator supplies a job ID. Never accept a grant, target, privilege, clock or supervisor from request JSON.

1. The approval adapter verifies a fresh hardware decision, device policy, operator eligibility, selected account and target, requested level, reason and required notices. Return the approved record or refuse. An identity token alone cannot approve a job.
2. The gateway uses the lifecycle transaction and computer reservation. A job ID is single-use in its account. The ledger stores the selected grant fields and timestamps. Keep secrets out of the reason.
3. The private transport calls `customerSessionManager` on the enrolled host. Keep host authentication and the terminal channel outside the journal. Return a connection handle only to the authenticated operator. Never serialize the handle into a browser response.
4. On manual close or disconnect, call `close(job)`. After an interrupted request or on a deadline alarm, call `reconcile(job)` for the original operator and account. Reconciliation never starts a session. A missing or partial shutdown report leaves the reservation in place.

## Staff request eligibility

The persistent gateway checks the signed Staff request before asking the
job owner for approval. Supply the issuer, its current public signing keys
and the enrolled operator subject through the trusted service configuration.
The private device exchange owns the pending job, records its actual start
in Unix milliseconds and returns the access token only to this verifier.
Do not accept a token or key set from the caller. Keep the exchange private
and single-use. A valid request still requires the separate job decision
and an independently enrolled host. Closing and reconciliation must continue
to work after the request expires.

The local tests use synthetic identities. A live deployment still needs the
private device exchange, a verified job decision, host enrollment and
independent shutdown evidence.

## Supervisor requirements

Use a machine-local exclusive section for admission and shutdown. Track the actual computer, instance and current boot independently of gateway input. Use a trusted clock. Bound every transport operation so an unresponsive connection cannot hold the machine lock indefinitely.

- `claim` must check the live job reservation, approval and local lease and consume it exactly once. A sealed job stays sealed across restarts. Reject stale or mismatched jobs.
- `attach` returns an opaque terminal handle after connection, without waiting for the user to finish. The host supervisor must enforce the absolute deadline even if the gateway disappears. The deadline is the earlier of grant expiry and two hours from the original grant start.
- `seal` prevents new connections for that job, even if a delayed start arrives after closure. `terminate` ends only that job's supervised workload. Both must be idempotent. Shutdown may run on both sides of a failed handoff.
- `observe` reports the grant and connection independently from current host state, with a fresh timestamp. Never synthesize success from an expired deadline or a successful stop request.

Import the implementation alongside the grant, storage and database modules. No schema migration is needed. Keep installation configuration, host pins, identity assignments and live verification evidence in the deployment system.

## One delivery per job

The gateway stores `dispatchedAt` on the original job in the same transaction
that verifies machine ownership. The internal start callback consumes the
reservation after enrollment validation and before the host claim. A lost
reply requires closure and reconciliation. It must never trigger a second
start. An older job without this field can still close, but cannot dispatch.

Treat this transition as the one gateway dispatch decision. An adapter must
bind the host's local acceptance to that delivery without consuming the same
database transition twice. Keep local duplicate suppression durable across
restarts. A dispatch timestamp proves neither operator attachment nor an
active grant. Keep the grant, host and operator checks independent.

## Host evidence and time limits

Pass both deadlines to the host in Unix milliseconds. Admission ends at
the earlier of Staff eligibility and the hard stop. Enforce both locally
without extending either during transport or a restart. Recheck admission
before handing the terminal to the operator, including after ledger commit.

Read the enrolled computer ID, publisher state, durable seal and local
service state independently of the requested action. Report running only
with the applied lease, active guard and active terminal. Report stopped
only with the seal present, applied lease absent and both services inactive.
Return no report for partial or unavailable state. Confirm the grant and
operator connection separately. Keep the reservation until the same job
has a fresh shutdown report with publishing off and the local seal intact.

## One request per job

The backend creates a private pending record before the Staff device
exchange. Select the exact computer, instance, boot, account, box, operator,
privilege, nonempty reason and absolute expiry first. A support assistant
may fill in the reason from the request. Keep chat text and links outside
the ledger. The expiry must be within two hours of request creation.

Read that record through `pending(job)` on the authenticated backend.
The serializable attempt marker stores the creation time under the account
and job before exchange. It grants no permission and reserves no machine.
Even a failed attempt needs a new job. Keep the existing job owner’s
atomic consumption check. A different request must never reuse an exchange.

The same Staff ceremony may supply both eligibility and a separately
verified decision for the exact pending request. The decision reader
must not prompt again, infer approval from the role, or accept a deployment
receipt as support approval. An absent decision prevents dispatch. Closing
and reconciliation do not ask for an exchange. The tests simulate the
private owner and count calls. They do not verify a hardware ceremony.

## Saving a request

The private application builds `attendedRequest` with the uncached system
pool, current verified enrollment, authenticated operator and policy-selected
level. Only the short reason comes from the request. Keep chat history out of
the ledger. The server assigns the job ID and a two-hour limit. No approval,
reservation or permission exists at this point.

Rebuild the same service from fresh trusted records before calling `open`
with the job ID. A changed machine, boot, operator or level stops the
request before the Staff exchange. The original gateway handles closure
and reconciliation even if the enrollment has changed. A failed exchange
requires a new request. Never retry a dispatch.

This library has no public route. The private application must still
supply the authenticated Staff exchange, decision and host adapters.

## Reading the host report

Use `recordedAttendedReader` with the trusted system pool. It builds
`attendedReportReader` from the original durable reservation receipt.
Keep the reservation revision (a unique UUID for that reservation), exact target
and decision SHA-256 unchanged across restarts. Never reconstruct this record
from the current lock. Use the reader as the supervisor's observe callback.

The private owner authenticates both sources. Read the current reservation
before and after the host observation. The enrolled host must bind the fresh
challenge, original reservation and local job name to the five fields from
`host_readback`. Use the job UUID without hyphens after the maintenance prefix.
Do not add the challenge to a cached response or trust a caller's clock.
Cancel pending reads when the signal aborts.

The reader dates the observation at the start of the read and rejects any
round trip of 30 seconds or more. Missing evidence leaves the reservation
in place. Only the existing ledger transaction can confirm closure and
release the machine. No network service or new permission is installed here.

## Recovering interrupted requests

The private decision owner supplies the SHA-256 of the exact approved
decision bytes checked by the host manager. The ledger stores that digest,
a new revision and the selected target in the same transaction as the
reservation. It never saves a bearer token or an operator credential.

The dispatch timestamp remains a separate event. If the process stops
before dispatch, a fresh service instance can request cleanup and verify
the original reservation. It must receive the same fresh, sealed shutdown
evidence as any other job. Never use an empty dispatch time as proof of
shutdown. A missing receipt or changed lock requires reconciliation.
