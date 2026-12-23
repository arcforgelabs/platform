# Writer restore host (#2059)

Disabled source only. Hold creation until the reviewed live adapters and
activation procedure are included in first boot. The host cannot be administered over SSH. It must independently
observe the pause, wait at least 490 seconds and all prior expiries, verify a
fresh Staff approval and restore only the exact GitHub policy. Loss of this
host leaves a stopped writer stopped. Emergency recovery remains separate.

One Sydney Nanode in the existing account (US$5/month before tax). Account
control is shared with OpenBao, a risk accepted by Samuel. No Google signer,
recovery material, gateway key or general operator shell belongs here.
Each of the five separate signing services must hold permission for only its
own Google KMS key. The restore box has none.

Use the bootstrap README to prepare the dedicated encrypted state, then
apply the reviewed tailnet rule. Use a dedicated join client restricted to
tag:writer-restore. Refuse a saved plan unless it adds only the firewall,
one single-use join key and the host. Verify the firewall is attached from
creation and pin the unique tailnet address before admitting restoration.
On a failed join, check the existing device and revoke unused enrollment
before considering any separately reviewed replacement. Never retry a
creation with an unknown result. Changes to first boot require a new
reviewed deployment because instance metadata is ignored after creation.

## Disabled first boot

OpenTofu packages an explicit list of source files from the same reviewed
checkout. Render from the full repository. The plain cloud-config pins the source digest. The old inline gzip
payload exceeded Linode's 65,535-byte limit. Keep first boot disabled
until private delivery is reviewed and qualified.

Use python3 -I -B tofu/writer-restore/prepare-bundle.py with a private
directory on a reviewed checkout. Compare the file digest with the
OpenTofu digest. Review the exact source list for secrets. The payload
contains source only. Never include environment, plan, state, auth keys
or signing material. No upload or signing command is admitted here.

Qualify the operator dependency in a clean Python 3.14 virtual environment.
From this directory, install with python -m pip install --only-binary=:all:
--require-hashes -r requirements-stage.txt and run python -IB test-stage-sdk.py.
This uses synthetic credentials, real SDK signatures and simulated storage.
Never ship the signing SDK, credentials or staging code in the host payload.

Cloudflare documents conditional PUT but does not promise conditional DELETE
in https://developers.cloudflare.com/r2/api/s3/api/. Require uninterrupted
exclusive ownership before staging. After the single create-only PUT, verify
the original nonce, bytes and quoted ETag. On this one file only, send one
signed DELETE with a deliberately mismatched If-Match value. Require HTTP 412
and an unchanged readback before signing a ticket or opening the private plan.
If the condition is ignored, the boot file may be gone. Stop and reconcile
any failure without a retry or matching delete. See staging-owner.md for the
durable records. Keep the object reserved through expiry of both temporary
sessions and the ticket. Follow stage-custody.md for the separate staging
and download credentials. Never give the host the staging session or parent.

Before production, authorize temporary object staging separately. Place
only boot/<digest>.json in the existing private writer-restore bucket.
Keep the state key and lock out of scope. Sign a 900-second path-style
R2 GET for that exact object with auto region and only host signed.
Pass the digest, UTC issue time, download key ID, GET-only session token
and signature through private encrypted plan inputs. These link components
remain in metadata, cloud-init cache and encrypted state beyond expiry.
Treat the link and token as secrets. Never print either. Do not enable debug or trace logging, shell tracing, raw JSON
output, plan dumps, provider request logging or cloud-init log export.
Encrypted state does not protect logs. Only report redacted outcomes. Reject a bad digest, stale plan or unverified object before
apply. Check all three resources after interruption. Do not retry.
After successful qualification, remove the unchanged object conditionally
under continuous custody and verify absence independently. On every outcome
retire all temporary staging and enrollment permissions. An unresolved file
or host stays held for independent reconciliation.

Boot metadata is immutable and ignored after creation. The delivery
ticket is optional only for read-only planning. Before retiring the
temporary enrollment client, omit the ticket and require a native plan
with zero changes. Never apply a ticket-free plan. Every resource checks
for a real issue time within five minutes at apply. Any missing ticket
or expired window refuses creation. Before creation check the digest
against the reviewed source bytes. Limit plain cloud-config to 16,000
base64 characters including up to 512 ASCII bytes of enrollment data.
An oversize key must stop the host purchase. Reconcile any partially
created firewall or enrollment first.

A clean plan cannot attest the boot image. Independently verify the
actual device, installed digest against the original saved receipt,
private address and firewall. Never reissue a ticket to check these.
After enrollment retirement use the independent approved readback
route. If it is unavailable, hold activation. Updating source after
creation never upgrades the host.

The installer fetches once over HTTPS after masking the units and
before joining. It follows no redirects. The installer checks length
and the reviewed SHA-256 before unpacking. It never executes remote
installer code. No reusable R2 signing credential goes to the host.

Before joining the tailnet, the installer masks all five units and creates
locked system accounts with private state directories. It runs import
checks as those users. The units have no install target, refuse manual
start and end in failure even if someone removes a mask. No listener,
authority database, signing material or activation switch is installed by
these checks. Replacing the disabled units requires a new reviewed change.

| Account | Allowed work after qualification |
| --- | --- |
| writer-observer | Collect independent evidence. No lease access. |
| writer-supervisor | Own the sole SQLite authority under /var/lib/writer-supervisor. Verify signed release separately. |
| writer-restore | Hold the global lock during one attended restore. Keep its private journal outside the database directory. |
| writer-dispatch | Request the pilot lease after authenticating the operation and validating the order digest. |
| writer-jwks | Return only GitHub's public verification keys to the authenticated dispatch process. |

The import checker now travels in the same digest-verified private bundle.
The privileged installer runs it only as each locked account. The new
account uses its own private primary group and no supplementary groups.
The tmpfiles rule creates /run/writer-jwks with mode 2750, owned by
writer-jwks with group writer-dispatch. The group inherits access to
keys.sock at mode 0660. Dispatch cannot replace directory entries. The
helper gets no membership in writer-dispatch or writer-fence.

The masked helper unit calls the factory check only. It denies IP access
and network binds and allows only local sockets. No listener starts.
The four existing units retain their original network restrictions.
Before live use verify the account lock, directory ownership and group
inheritance after boot, the two real UIDs and the dispatch peer check.
Review an isolated outbound route for the helper to resolve and verify
https://token.actions.githubusercontent.com/.well-known/jwks on TLS 443
without a proxy, redirect or credentials. Verify the system trust roots
and denial of other destinations. Provide a separately reviewed service
entry point and lifecycle before enabling the bounded serve loop. Keep
the original dispatch sandbox offline.

The dispatch account checks that dispatch_transport.serve_one and the
pilot engine load from the sealed bundle before enrollment. Their imports
include the creation and removal adapters and release_snapshot.py. Only
the reviewed dispatch path is reachable from this transport. Local owner
code must supply an authenticated Review for the exact order digest. The
TLS peer sends only that digest. It cannot select the review, the code or
the deployment data. No per-run release is packaged. Missing delegation,
owner review or qualification stops dispatch before a lease.

No job credentials, provider tools, client pins or listener are supplied.
The boot checks must never invoke either adapter. Leave the dispatch unit masked pending separate
review of transport, network isolation and service wiring.

The disabled proof adapter `dispatch_socket.Provider` takes exclusive
ownership of a pre-opened TCP listener for one pilot order. It never
binds a port. Only `writer-dispatch` can own it. Before activation a
reviewed OS handoff must supply a non-inheritable descriptor on the
installed restoration host's exact private IPv4 address and port 9444,
bound to `tailscale0` without port sharing. The handoff must retain no
duplicate descriptor and close the listener on dispatch failure. Do not
forward requests through a proxy or share the Google socket on 9443.

The disabled `dispatch_handoff` adapter implements that transfer for one
approved order. It has no configured installation, executable launcher or
unit. A trusted launcher must separately provision the exact Tailscale
IPv4 address, delegation digest, order digest and both process IDs in each
process. Both processes run as the locked `writer-dispatch` UID and GID
in the same PID namespace. They need a dedicated connected local sequenced
packet socket with credential passing enabled. Establish it under the
actual process credentials. A socket pair inherited from a privileged
parent fails the peer check.

Only the short-lived host process calls `dispatch_handoff.deliver`. It
checks the peer, order, interface and address before listening. It passes
one non-inheritable descriptor and closes its own copy before confirming
release. Neither the service manager nor another process may retain a copy.
The disabled `dispatch_launch` module owns the private rendezvous. A
trusted local launcher must provide its Order in a dedicated host
process and its matching Runtime in the sandbox. Invoke `host_main` once
and admit the sandbox only when the private socket in the dispatch
state directory is ready. The host allows ten seconds for connection.
Both processes must use the same protected dispatch journal. The host
records `handoff-create` or `handoff-remove` exclusively before transfer.
The marker survives failure and process restart.

After authenticating the request and checking local approval,
`dispatch_transport.serve_one` uses the private handoff and requires
host exit via pidfd before setting PROOF_HOST. The existing engine
still checks review and approval and takes its single supervisor lease.
The sandbox clears registration and closes the provider and observer
connections on exit. Terminate both single-order processes on error.
Reconcile the journal and supervisor hold without retry or deletion.
No launcher credentials, unit changes or network activation are included.

Supply this provider as `ProofHost.register`. The provider serializes
up to 64 connections in 30 minutes, with a 12-second outer limit per
connection. Each signed read still requires the original proof protocol.
Pin the first verified release device and then the distinct writer
device for this order. Refuse replacement, phase regression and any
additional tag. A failed handler closes the window. Reconcile the
original dispatch before considering a new order. Each call checks
listener health before and after work. A loss during submission leaves
the order unresolved, including when the provider may have accepted it.
The worker must close and join with both verified peers and no active
connection before the local completion service can run. Neither listener
closure nor a socket error releases the supervisor hold.

The masked units currently have private networking and AF_UNIX only.
Before activation separately review the descriptor handoff, private
Tailscale ingress and local peer lookup, fixed GitHub key retrieval,
TLS identity and independent owner and dispatch signatures. The observer
needs its own authenticated local control channel and live evidence
from both audit sources. Keep the supervisor, observer, restore and
dispatch state directories isolated. No unit or firewall changes are
part of this adapter.

The disabled dispatch account also imports the private HTTPS handler
and Google peer verifier. The Ubuntu 26.04 image installs python3-jwt
alongside python3-cryptography for RS256. Check both against the real
image before activation. No private key, bearer or Google credentials
ship in the bundle. No listener starts. The tailnet still refuses
inbound connections. The presence of the shared cloud modules gives
this host no signer identity or access to Google KMS.

The local client in scripts/runner-canary/fence_socket.py uses one Unix
SEQPACKET connection per lease at /run/writer-supervisor/fence.sock.
The kernel supplies credentials on connection and on each packet. The
supervisor checks the caller account. The client checks the supervisor.
Use the same process and group for each end throughout the connection.

Send canonical JSON with op set to acquire and pin set to the control
digest for restore. Dispatch uses the delegation digest and must supply
scope. Only the supervisor chooses pilot. Neither client supplies a target.
The reply carries identity, generation and pause_id. A check request has
only op set to check. Only a true current response permits work. On a
failed check abandon the connection. Disconnect never frees the attempt.
There is no release request on this socket.

Before activation, verify the actual plain metadata size and one-time delivery,
the five kernel identities and isolation on the chosen image. Provide
the independent audit feed, approved public pins, Staff approval adapter,
host address check, durable journal, and supervisor process that binds
the socket and proves the old executor stopped before accepting signed
release. Keep all clients away from the database. Gateway 1 owns external
dispatch authentication. Do not share this pilot identity with Console.

Run python3 -I -B tofu/writer-restore/test-firstboot.py from the repository
root with OpenTofu 1.13.1, PyYAML and systemd-analyze. This uses a dummy
join value and no backend. Run python3 -B scripts/runner-canary/test-fence-socket.py
for kernel socket checks with a synthetic account map.

## Observer evidence contract

The disabled observer imports restore_collector.Collector. Its audit method
implements the existing service.audit(pin, nonce, fence) call. Only trusted
host wiring may select the active installation digest, lock identity,
pause UUID, start time and public key pins. The restore client receives
only the aggregate isolation statement. No signer or transport is enabled.

For every sample, collect(challenge) must obtain one signed statement per
source in parallel within the five-second budget. Return pairs of source
name and (canonical JSON bytes, Ed25519 signature). Preserve duplicates
so the collector can reject them. Use independent audit
identities for github, issuer, requester, verifier, publisher, cleanup,
inspector and openbao. Their public pins are distinct from the aggregate
audit pin. Never reuse workload signing keys or trust client-supplied pins.

Each source signs the exact challenge including installation, fence,
pause_id, since, as_of, nonce and a new collection UUID. Include the source name.
Set complete and cumulative to true. Require empty interruptions, pending
and uncertain arrays. Report last_expiry with nonnegative Unix seconds
for assertions, sessions and providers. Use zero only for verified absence.
The seven channels must attest continuous pause. The separate OpenBao
source must attest continuous absence of the exact delegated GitHub policy.
Sign the canonical bytes after the writer-2059/isolation-source prefix
and one NUL byte. The collector verifies every reply before requesting
the aggregate signature under the distinct writer-2059/isolation domain.

Any failed sample stops this collector. Reconcile before a fresh wait.
The highest expiry per category controls the existing 490-second barrier.
These statements require independent continuous history. A snapshot of
current status cannot establish coverage. This contract does not authorize
sign-out, retirement or supervisor release.

Run python3 -B scripts/runner-canary/test-restore-collector.py offline.
