# One temporary state key

Disabled broker source for the exact setup window. No new Staff read. No
deployment or replay.
The broker opens the state lease after Staff acceptance, before constructing
Readback and before Resident takes the boot inventory. Keep it through the
last boot removal comparison. Exact account inventory must progress from the
original set to original plus state, then plus boot, then back to state only
above the original set, then back to the original. No ignored token IDs.

The state key uses the existing pinned R2 item-write policy on the single
dedicated bucket, expiring at the approved UTC end within 1200 seconds.
Only the name seed differs. The direct ID and SHA256-derived S3 secret carry
bucket-wide authority including boot objects. The two intended object paths
in the durable request constrain the planner contract only. The policy cannot
enforce them. No additional session token is introduced.
The reviewed private planner must constrain its exact versions.tf, default
workspace, state and lock keys, inherited lock and process tree, backend list
queries and any provider plugin access. Never log, persist or forward the key
to the boot issuer, watcher or host. A requirement for provider-enforced
object scope would need a changed credential model and separate review.

The fixed broker installation supplies state_gate and serve_state(pins, pair).
The latter is a private local context opened once with a tuple of two strings.
It must admit only the exact prebound planner identity on the signed attempt,
release only after independent boot and window checks, enforce the deadline
and close and drain even on loss. Never wait for boot during context entry.
The broker starts serving boot after that entry. Its exit precedes state
deletion. No untrusted callback or runtime path selection is permitted.

An independent protected authority must implement the following gate methods.
Only literal True is accepted. Use separate durable state-only claims.
No API handle, token, raw inventory, or secret goes to the gate.

* current(pin) verifies continuous signed window custody, supervisor, isolated
  broker and independent cleanup. It must remain valid for retirement after
  operator loss. Refuse future issues on stop.
* arm_once(binding, request) independently reconstructs the canonical request,
  proves the original inventory digest, exact bucket, policy, name, absolute
  expiry and distinct boot reservation, and arms independent retirement
  before permitting submission. binding is SHA256 of those bytes.
* claim_post(binding) exclusively consumes the create intent before POST.
  received(binding, key_id) durably records the returned ID even after stop.
  owned(binding, key_id) requires authenticated creation provenance, exact
  scope and inventory. claim_delivery(binding, key_id) is one-use.
* drained(binding, key_id) latches stop and proves planner shutdown, no
  in-flight handoff and either boot never started or boot retirement complete.
  claim_delete(binding, key_id) independently rechecks exact ownership, scope,
  drain and account inventory and fsyncs exclusive deletion before submission.
* denied(binding, key_id) requires independently confirmed original inventory,
  authenticated deletion and the broker's successful control and withdrawal
  observations. No second key or separate master-token probe is authorized.

Only the locked broker retains the original issued bearer in memory through
deletion. It calls the [account token verification endpoint](https://developers.cloudflare.com/api/accounts/tokens/methods/verify/)
before delivery and after removal. Require HTTP 200 with the exact active ID
first. Missing proof prevents delivery and still enters the deletion path.
The independent drain gate must permit cleanup of a never-delivered owned
token. After exact deletion and inventory restoration accept only an explicit
invalid-token envelope (code 1000, exact message Invalid API Token and HTTP
400, 401 or 403). Cloudflare does not guarantee this specific deleted-token
response. Any other response remains unresolved without a retry.
The same broker separately checks storage access with the same key against
only terraform.tfstate.tflock. It signs one GET before delivery and one after
withdrawal inside the original window. Require 404 NoSuchKey first and 403
InvalidAccessKeyId afterward. The broker discards an unexpected lock response
and refuses to continue. No state download, lock write or list by the probe.
A generic refusal, timeout or unexpected response leaves cleanup unresolved.

The broker's finally block is only the normal withdrawal path. The external
retirement authority must cover failures before ID capture, cancellation,
expiry and process death with the same one-use claims. Reconcile ambiguous
POST/DELETE independently. Never delete by name or retry an uncertain request.
The 1170-second minimum left for boot still applies. All broker calls must
fit existing ceilings including the 65-second minimum before each curl.
Missing time or evidence leaves the reservation held. No independent gate,
live issuer, planner transport or production qualification is supplied here.

## Private planner connection

Bind the broker's serve_state field to stage_state_channel.serve_state and
its separate stage_state_channel.INSTALLATION to the trusted local gate.
The exact broker process opens one client after the state key is issued.
It serves in parallel with the boot operation. The gate pins the root planner
Party independently before any connection, including a retained local pidfd.
No Staff socket, caller-provided target or peer self-description is accepted.

The exact root planner process enters stage_state_channel.listen(window, attempt)
after watchdog arming and before Staff delivery, then calls the yielded receive_state(pins, planner)
context factory once after the approved offer is ready. Supply independently
verified supervisor Pins, broker pidfd, and a local pidfd for the planner.
Keep the same receive context around the entire fixed plan, attended approval,
recheck, approved apply and result recording. Keep the process and pair alive
until acknowledgement. The connection does not approve any operation.

The broker's current(pins) must verify continuing signed custody and both
deadlines. ready(pins) must authenticate the qualified boot and exact planner
offer. claim_once(pins) must durably consume the one transfer before sending.
finished(pins) must independently verify that exact offer's terminal outcome
and that no further plan or apply is possible before sending the final reply.
These checks must be independent of the planner packet itself. Each channel
gate runs in a separate daemon thread with no key or socket argument. The
broker waits at most three seconds per gate. The installed authority must
bound its own work and never hold a lock needed for withdrawal while waiting.
A late reply cannot resume delivery. Treat a late claim as consumed.

All state channel waits end 300 seconds before the earlier watchdog or UTC
deadline. Finish the approved plan and apply before the boot context returns.
On normal broker exit allow at most five more seconds for authenticated
completion, clipped by the same reserve. Failure or timeout shuts down both
socket directions before a bounded half-second join. A connected silent
planner therefore cannot consume the withdrawal budget. The reserve covers
four single-page provider calls with a 65-second admission check per call
plus the account verification. Longer inventories and boot cleanup still
need independent scheduling within the original window. No reconnection,
reissue or replay on disconnect, abort or missing acknowledgement. Keep the
independent state_gate drain, retirement and explicit denial requirements.

For the five-worker path the planner must be a distinct, newly forked child
of the service launcher in supervisor after arm. Never move a pre-existing
outside process into the unit. Enter stage_linode_wire.armed_planner only
after independent arm validation. The installation must verify the durable
hold, exact launcher, watchdog, worker cohort, process handles, withdrawal
marker and both clocks for armed(). Publish listening_once only after both
listeners are bound. The Staff coordinator must authenticate this original
planner before sending either wrapper. Linode connects after readiness.
Keep the planner alive until the Linode supervisor finishes and withdrawal
of its child logins is independently verified. Finish the state handshake,
exit the planner, then independently prove drain and withdraw the state key. A missing receipt blocks release. This source
does not yet launch the planner or provide the installation bindings.
