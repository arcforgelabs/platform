# Console artifact delivery · #2059

**Historical #2059 design.** Do not activate this route or use it for recovery.
Follow [the Console release guide](../../docs/releasing.md#publish-console-code-before-v0) for code changes.

This is an offline target policy. There is no installed adapter, credential,
workflow dispatch, live grant or change to the current [release route](../../docs/releasing.md).
A source merge cannot activate it. Do not use the compute canary's identity,
bucket, signer, workspace or provider grants for Console.

## Engine boundary

The trusted engine supplies the Engine and Journal ports in console_route.py.
Load the policy and its sibling platform-reviewed-apply from a single pinned,
trusted engine tree. Only pure comparison helpers are used. Never import from
the release candidate. Verify the engine digest over the entire trusted
closure including those helpers. Deny promotion until the shared engine
implements and independently verifies every port and these conditions.

1. Manually select a reviewed main source for console-production through Platform
   Deploy. Admit only a successful first attempt with the verified production
   environment, reviewer, workflow SHA, approved channel and publication proof.
   Fetch the authenticated confirmation from that run. Bind its canonical JSON
   SHA-256 to the order. Obtain the exact git archive used by bundle_digest.
   Check UI review for these exact bytes, including on recovery. Do not substitute
   a rebuild. Verify the prior identity independently using current traffic,
   provider and successful journal evidence.
2. Use a private full refreshed plan and trusted OpenTofu 1.13.1 with the reviewed
   provider locks, default workspace, fixed Console backend and immutable inputs.
   Bind lineage, serial, backend, configuration and runner generation to the
   state digest. Verify the selected archive against the actual workspace,
   prohibit overrides and targeting. Recheck effective binding targets and
   secret versions privately, including out-of-band configuration. Reject any
   migration, new schema dependency, pilot activation or listing effect.
   Keep the approval for deferring migrations specific to the reviewed cut.
3. prepare records one immutable Deploy order under the shared Console lease.
   Exclude concurrent operations including the existing gateway. The state
   lock alone cannot serialize both writers. Use durable unique constraints
   on Deploy, confirmation run and saved plan. Review the actual protected
   plan independently. Only the scope digest and nonsecret receipts may leave
   the boundary. Never export plan JSON, bindings, inventory or provider output.
4. Require separate fresh native Staff hardware approval bound to the exact
   scope, operation, enrolled identity, job, generation and expiry. Every
   verified gate must read authenticated evidence for that order. Do not
   accept user-supplied flags. consume_and_start must atomically validate
   that approval, current lease, state, prepared order and generation,
   consume the permit and append start before a single apply_saved call.
   Install a durable Console fence in that transaction. Key every effect,
   exit, independent read and journal transition by scope digest, pause UUID
   and generation. Never drop this fence on process death or lease expiry.
   Reject stale generations and require one fenced runner at dispatch.
   Use exactly the bytes passed to show. No second plan or CLI arguments.
5. Journal per-job start, terminal status and redacted tail. Keep the target
   fenced across lease handoff until independent observation. An interrupted
   attempt, missing exit, failed observation or missing cleanup blocks every
   new write. Use reconcile with independent read-only credentials and the
   original journal only. Compare actual provider version and traffic,
   state, served assets, health and all POSTCHECKS. Require audit and verified
   credential retirement before closing the order. Use separate Console
   clients and policies. Authenticate provider, state transition, sign-out,
   cumulative audit, credential retirement and cleanup receipts independently
   against the complete observation and attempt. Preserve the evidence
   privately under the observed digest. Atomically compare the unresolved
   attempt and release its fence only when recording verified. A missing
   exit requires reconciliation of the actual effect with the original start. No apply on readback.
6. A repair is a new reviewed forward cut with recovery_of bound to the
   held scope. Establish the observed baseline first. Require new source,
   UI approval, confirmation, state capture, plan, review, hardware approval
   and admission. Preserve access revocations, the rehearsal and Ultra
   retirement. Never replay an older order or roll state backwards.
   Trust restoration of the writer itself belongs to the independent
   recovery service. It cannot grant a Console write.

Run the offline checks with
`python3 -I -B scripts/release/test-console-legacy.py`.
The fixture engine tests the target policy only. Production qualification
requires an installed authenticated engine, independent recovery, approval
and journal receipts, and separate live authorization.

## Read the GitHub confirmation

From the trusted engine checkout with current remote refs, use the private
order's run number, workflow commit, target, resolved channel and source commit.
Use the full commit hashes. The reader needs GitHub read access and local Git
objects. It does not execute the selected release.

```sh
python3 -I -B scripts/release/read-confirmation.py "$run" "$workflow" console-production "$channel" "$source"
```

Compare the printed SHA-256 with the order's canonical confirmation digest.
The reader verifies the hosted run, protection and reviewer, both artifact
downloads, and the release owner's source, publication and bundle checks.
It refuses a changed workflow or resolver, a changed environment or expired
artifacts. Keep this check inside the exclusive lease when connecting the
engine. It cannot reserve an order, authorize a write or establish that an
earlier approval is unused.

## Keep one Console attempt across restarts

The authority service uses the shared [dispatch lock](../runner-canary/dispatch_fence.py)
with a separate Console installation, delegation and audit key. During authorized
offline provisioning, include `console-production` in its target list and call
`console_journal.install` once before accepting any reservations. Never create
or replace a database on startup. Keep the old writer excluded under the same
operational lock. This source does not install a service or grant access.

Reserve `console_journal.reservation(order)` with the authority for this target.
The reservation omits only the pause and generation the authority assigns.
Replace those two fields with the lease values before preparation and review.
Supply the original live lease only for preparation and start. Check runner identity before starting.
Use Journal as the private journal and its consume_and_start as the engine
method. Its local verifier must independently authenticate the exact native
Staff approval, operation, enrolled principal, job, runner, state and expiry
inside the transaction. Return Admission with the unique approval digest.
Never expose the journal, callbacks or database to a workflow.

On restart, recover the original attempt and order from the protected service.
A missing exit permits readback only. Keep the independent auditor separate.
It must verify the complete observation digest and shutdown before signing
the shared release challenge. The database records a verified outcome only
in the same transaction as signed release. A later held observation blocks
a pending release. An unstarted reservation needs independent proof that
no executor or access survives before signed retirement.

Run `python3 -I -B scripts/release/test-console-journal.py` with the dispatch
dependencies installed. This exercises a temporary database and local test keys.
The installed Staff verifier, observer and exclusive production route remain
required before activation.

### Hand a failed write to a forward repair

Keep the original lock when the outcome is unknown. First reconcile the
original attempt. Only after a held result can the independent supervisor
call `handoff_failure`. This reads the live baseline again. Require proof of
failure for that exact attempt, a complete serving version, verified state,
all postchecks, shutdown, audit, sign-out and retired access. Never classify
missing evidence, partial traffic or the desired files as a failed write.

The independent auditor must reconstruct the SHA-256 of the canonical JSON
array containing `console-failed-v1` and the complete fresh observation.
It must authenticate the failure and the observed baseline independently
before signing that completion for the original dispatch challenge. The
transaction records failure separately from success. A later hold blocks
release. Keep the original order, proof and signed retirement record.

After signed failure, only a new order linked to the failed scope can start
Console. Bind it to the observed artifacts, version and state. Require a new
source, Deploy, confirmation run, plan and hardware approval. An abandoned
reservation cannot erase the link. Restore stays blocked pending repair.
No automated retry, credential reuse, rollback of state or live enrollment
is provided. If the baseline cannot pass the checks, keep the hold for
independent investigation. Install this schema only at first provisioning.

## Check the protected delivery job

The manual [Console proof job](../../.github/workflows/console-delivery.yml)
reads one record. It has no apply step. Keep `CONSOLE_DELIVERY_ACCESS` off
and `CONSOLE_DELIVERY_SCOPE` absent until an independently admitted service
can reserve and consume the exact order once. A green job alone never
authorizes a write. A skipped job supplies no evidence.

Require the production-release environment and GitHub-hosted Ubuntu on main.
Before dispatch, the independent service must check the confirmation, private
order, deadline, job exclusivity, network path and remaining shared budget.
Bind the dedicated federated Tailscale client and audience to this repository,
workflow, environment, event and main branch. Restrict it to the temporary
`tag:console-delivery-2059` and OpenBao TCP 8200. The environment supplies
`CONSOLE_DELIVERY_TAILSCALE_CLIENT_ID` and `CONSOLE_DELIVERY_TAILSCALE_AUDIENCE`.

Only the reviewed order digest and its Unix deadline are dispatch inputs.
Check the sole authorize job, actual run, first attempt, source and inputs
while waiting for review. The OpenBao owner must independently verify the
dedicated JWT mount, audience `arcforge-console-delivery-2059`, immutable
repository and owner IDs, exact workflow and commit, run and GitHub-hosted
claims. Require a service token limited to one use and at most 60 seconds,
no inherited grants, no default policy and no renewal authority. Permit
only the first proof version on the one run path. Require create-only
publication, retention of only that version and independent inventory checks.

Check the printed digest against the independently created five-field
record and fresh challenge before expiry. Bind the exact authenticated job
and result to the private service's atomic admission. A second login must
never open another permit. Keep the native Staff approval separate. On any
failure or uncertain result, stop and reconcile the original job. Retire
access even on cancellation. Disable both repository settings, withdraw the
role and outstanding credentials, verify denial, retire the proof, client,
device and network rule, then independently verify cleanup. No state key,
provider credential, private plan or raw OpenBao response belongs in GitHub.

## Consume the delivery proof

At first provisioning, the private journal requires both a Staff receipt and
a Delivery from the trusted verifier. Before returning it, authenticate the
exact authorized GitHub job, run, main workflow commit, approved environment
and digest against the independent publisher. Never derive the expected
challenge or expiry from the job. Recheck the deadline at start. The journal
recomputes the digest for this order and consumes the delivery run, job,
challenge and proof in the same transaction as the Staff receipt and start.
Repeated logins cannot start another order with those identifiers. A unique
constraint failure blocks the attempt and requires reconciliation. This
does not install the verifier or make an OpenBao login single-use.

## Prepare the private executor

[console_executor.py](console_executor.py) is an in-process Linux adapter for
the reviewed dev cut. It has no command line, listener, installed owner or
production grant. Do not run it from a workflow checkout. It requires the
following components from the trusted installation.

1. Pin the entire engine, Git objects, approval package and OpenTofu binary.
   Load the shared service as a package from the trusted scripts directory.
   Keep release and runner-canary on the trusted import path. The approval
   object supplies console, service, a pinned public key, the authenticated
   client and an attended review that issues and confirms exactly one job.
   No portable approval or automatic signature is accepted. Issue 2059
   accepts a first GitHub attempt only. A new run needs another touch.
2. Provision the dispatch authority and Console schema only on an empty,
   independently enrolled installation. Existing schemas require a separate
   reviewed upgrade. Only the private supervisor can supply the pin, current
   authority, immutable request and authenticated owner and observer objects.
   Request fields are deploy, source, workflow, run, prior, baseline_version
   and recovery_of. Obtain prior artifacts and traffic from independent
   production evidence. Never accept a caller's inventory or gate decisions.
3. The owner's session must exclude the gateway and all other Console writers
   before planning. Pin a read-only source tree containing tofu/console,
   catalogue and customers, separate private HOME and initialized data
   directory HOME/data. Admit no unrelated plugins, CLI configuration,
   redirected backend or writable source. Preflight verifies the actual
   backend settings, provider binaries, default workspace, stack isolation,
   private encrypted storage, swap protection and monitored process group.
   Workspace returns those attested paths on every call. The executor
   compares all source files with the selected Git archive and pins the
   reviewed backend configuration and provider lock. The owner must verify
   the customer snapshot is still current. Refuse drift before review.
4. The owner supplies scoped credential contexts for plan and apply only.
   Bind the configuration digest, including variable identities and versions,
   to the current runner generation. Verify gates using authenticated records.
   Supply delivery only after independent proof publication and verification
   of the exact protected job. Review the full private plan locally. The
   apply context must be bound to this start and serialized with revocation.
   Session exit must retire access on every path and attest process exit
   before readback. Supervise cleanup independently on crash or timeout.
5. The observer uses independent read authority and a separate signing
   identity. On readback the observer records the exact outcome, cleanup and
   receipt with the shared service. Require a fresh signed verified result
   matching the local receipt as well as the Console postchecks before the
   local auditor releases the hold. A missing or ambiguous exit stays held.

For recovery, reconstruct only the original authority, journal, attempt and
order from trusted storage. Use lookup with the original key for a fresh
signed status. If there is no local start, keep the reservation and reconcile
with the independent owner. Never reconstruct a start from status. If a
start exists, use route.reconcile with Reader. This path has no write client
for the provider. Preserve evidence and follow the signed forward repair
procedure for failure. To withdraw the installation, stop admission first,
resolve all holds, retire access and verify denial. Preserve journals and
the previous healthy version. Never restore an old database over a spend.

Run python3 -I -B scripts/release/test-console-executor.py with the journal
test dependencies. The fixtures simulate OpenTofu and approval inputs.
They do not qualify a production installation.

## Compute for one Console order

The disabled Console private executor workflow takes a reviewed main commit
for the runner, a provider and a ticket digest. The separate release confirmation
still pins the payload. The proof-only workflow cannot authorize this runner.
The executor job itself needs production-release approval, authenticated job
provenance, Staff approval and a fresh explicit decision for the exact order. Preserve
all currently required hardware prompts. A repeated sign-in never counts as
a second decision.

Before dispatch the scheduling owner calls console_compute.dispatch under the
shared budget and order controls. The source is the runner commit. The request
digest covers the complete immutable release request. Use one durable lock
across providers, count all outstanding reservations and recheck the current
allowance at reservation. V0 prefers GitHub-hosted Linux. If GitHub declines
capacity or the estimate is insufficient or unknown, reserve an isolated
single-job Linux x64 guest in platform-console-production. Restrict this group
to the reviewed workflow. Verify isolation, registration, identity, destruction
and denial after use independently. If no qualified guest is available, hold.
Never send a production order to a shared CI runner or the old gateway.

V1 issue #3011 tracks Blacksmith as a second cloud provider. The synthetic
qualification checks remain available for CI. They grant no production access.
V0 excludes Blacksmith from scheduling, dispatch and workflow inputs. Pin the
ticket and provider before sending exactly once. Keep the workflow disabled
until reviewed enrollment. The CONSOLE_EXECUTOR_ENABLED, CONSOLE_EXECUTOR_TICKET
and CONSOLE_EXECUTOR_PROVIDER variables are scheduling filters only.

The separately installed approval.transport must authenticate the caller,
verify the exact protected run, job, environment decision and slot independently,
and bind the ticket and request to that session before releasing private input.
The digest alone grants nothing. Keep the common fence, journal, approval
signing keys, owner and independent reader outside both runners. The service
must commit the start before replying to the fresh spend query. Independently
read the committed start and matching receipt before apply. Require independent
readback and removal of temporary access even after runner loss.

Neither scheduler nor authenticated transport is provisioned here. A timeout,
lost response, expired ticket or interrupted job holds the original reservation
for reconciliation. Never retry on another machine. A later attempt needs a new
reservation, new protected run and fresh approvals. Status cannot restart work.

## Prepaid comparison

The offline `compare_prepaid` check covers the first live prepaid release.
It requires an independently verified Stripe pack list, shared Metronome
catalogue and private Writer value. Never derive those references from
the plan under review. Keep the plan, values and comparison inside the
private runner. Only the four credit bindings may be added to the existing
live checkout. All other changes must pass the original artifact policy.

This check cannot authorize an apply. The artifact executor still rejects
all binding changes. A live cut needs its own reviewed journal, verified
prior hashes, exact approved archive and attended saved-plan approval.

### Direct runner installation under #2059

The V0 entry point requires a trusted installed transport. It stays disabled
without that transport. Its authenticated session must bind the ticket to
the request and confirmed_cut (Cut in console_direct.py), including the
confirmation digest, run, workflow revision and desired artifacts. The
runner revision can advance independently. Keep the reviewed release commit
in the trusted repository and reject replacement objects. Never source
execution code from the staged release.

The supervisor holds writer exclusion across the legacy gateway and runners
through retirement. It supplies a private parent directory, mounts the full
staged input tree read-only for the process and supplies isolated writable
scratch space. It must tear down on exceptions and process loss. Its retired
check covers the mount, private data, session and temporary access.

The authenticated broker must enforce exact scope, expiry and single issuance
for a write against the matching committed start. Plan access permits reads
and necessary state locking only. Enforce the Console target and backend
outside the runner. Reject broader provider grants. Clean up even after a
lost response and verify denial after each context exits. A failed check
holds the order for read-only reconciliation against the original journal.
Never retry the write or transfer a grant to the fallback runner.

No transport, credential issuer, provider permissions or runtime enrollment
are installed by this adapter. The protected plan, approval, current binding
checks and postchecks above remain required.

## Private inventory in the direct executor

After the public checkout split, the release archive supplies only
`tofu/console` and `catalogue`. Customer data never comes from that archive.
The authenticated session must bind a Snapshot (private main commit and
customer Git tree) into its confirmed cut. The installed reader verifies the
private repository identity, non-fork status, main tip and untruncated tree
independently. It must supply only plain 100644 blobs through
`inventory.open_verified(snapshot)`. Hold the inventory writer lock through
the entire owner session. Closing the input stream must not release the lock.

The executor reconstructs the tree, checks the installed forms and stages
only the YAML files in private scratch. Keep the source, catalogue and
customer files together under the existing read-only mount. The snapshot
is bound to the plan state through the configuration digest. The reader's
`current(snapshot)` must verify the same live pin and lock before and after
credential issuance and at the final write guard. An unavailable reader,
stale pin or missing input stops the job. Never log the records or put
them in CI, the image or approval artifacts.

This change supplies no private reader credentials, live enrollment or
Cloudflare dispatch. The compatibility image remains provider-free.
