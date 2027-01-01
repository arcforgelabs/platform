# Team server support pilot and grant order

Replace `TEAM_ID` with the pinned team server ID from private inventory before comparing any exact value.

Decision packet for [#1534](https://github.com/arcforgelabs/platform/issues/1534).
Proposed, not approved for installation or use. This change has no production
entry point. The existing human support, build and deployment paths stay intact.

## Trust decision

| Field | Proposed contract |
| --- | --- |
| Workload subject | `arc-support-TEAM_ID-inspect`, issued only to the isolated Arc inspection client. Bind the subject to its enrollment, not to a caller-supplied label or the general Arc agent. |
| Attestation audience | Exact `arcforge:platform:support-pilot:TEAM_ID`; the approval/signing broker is the only relying party. Require the designated issuer, exact subject and audience, freshness, and proof tied to this operation and its ephemeral public key. |
| Signer and host trust | A dedicated, default-off OpenBao pilot CA and fixed signing role. Only the broker may invoke it. Only the pinned team server instance's pilot inspection account accepts that CA. No use of the Cloudflare human CA or the deployment operator CA. |
| Key custody | Arc's isolated client creates, uses and retires the ephemeral private key; the agent does not receive it. The CA private key stays with the designated custodian. Neither designation is made here. |
| Host acknowledgment | Authenticate the enrolled host separately from the workload. Bind confirmation to account, box, pinned instance and exact generation. Only the trusted host apply path may confirm after installation; a runner exit code or queued receipt is not confirmation. |

**Recommend** using the existing Platform-managed OpenBao custody process for
the separate pilot CA, if the authorized owner accepts custody. For attestation,
prefer the existing machine identity issuer only if its authorized owner proves
it can constrain the isolated workload and audience above without admitting the
deployment identity. Otherwise designate a separate issuer for that workload
alone. If no verified owner accepts custody, keep the pilot off rather than
reuse a human or deployment signer. CA custodian, issuer/attestor and grant
ordering owner are **unassigned**. Review routing is not a designation.

## One ordering boundary

Keep Keycloak authoritative. Platform's grant owner must fence every mutation
of the pilot grant against final admission and renewal for that box, including
administrative replacement. Prefer a Keycloak-side transaction or fence if
writers cannot all be routed through a single controlled owner. A Worker lock
around one Console route is not enough. Other boxes and human access keep the
existing behavior.

1. Before an external grant write starts, mark the pilot pending and deny
   admission and renewal. Publish a fresh, never-reused generation only for a
   known committed write. A replacement gets a new generation even if values
   are identical. Leave ambiguous results closed until reconciled with the
   authoritative owner. Do not treat D1 as a second grant authority.
2. Accept an authenticated post-install acknowledgment only for the current
   generation and the exact pinned instance. Ignore stale acknowledgments.
3. Bind attended approval to workload, instance, grant generation, exact key
   fingerprint and deadline. Reserve approval durably before signing, and
   record an issuance only when its outcome is certain. A lost result stays
   blocked; retries may only recover the original issuance.
4. Atomically consume a known issuance against the current enrollment revision
   and applied grant generation at final admission and check both on renewal. An update ordered first denies admission;
   an update ordered afterward stops renewal and requests closure of that
   scope. A crashed admission may burn the permit, never reopen it.
5. Arm the host-local cutoff before execution. Expiry must not exceed the
   earliest grant, approval, certificate or pilot deadline. Authenticated
   renewal must still be ordered with mutation. Delayed and replayed leases
   cannot extend their absolute cutoff or reopen a closed scope. After expiry,
   withdrawal, or loss of authority, close the pilot channels and verify the
   scoped descendants are gone. Preserve unrelated sessions. Do not claim a
   timing guarantee until the actual path is measured and its bound reviewed.

## Offline integration and remaining work

The test-only integration uses one local transactional authority and separate
synthetic verifiers for workload, attended approval and host applied state.
It does not implement production attestation, Keycloak mutation interception,
OpenBao signing, or authenticated delivery over a network.

### Disposable workload proof candidate

The machine certificate, staff JWT and mint roles, Console service account,
GitHub release identity, Octopool caller enrollment, and operator SSH signer
authenticate different callers or purposes. None supplies the pilot's complete
workload binding. OpenBao CA custody would be a separate decision, not proof
of caller identity. OAuth sender-constrained tokens are another candidate, but
there is no enrolled pilot issuer and broker verifier to reuse here.

For this offline proof only, use stock OpenSSH SSHSIG Ed25519 signing and
verification, not a custom signature verifier. The fixture enrollment maps the
isolated subject and revision to a trusted caller public key. The caller signs
the same canonical request with the enrollment key and a distinct operation
key, using separate signature namespaces. The request binds the exact subject
and audience, target, enrollment revision, grant generation, approval ID,
operation public key and fingerprint, and deadline. The broker receives no
private key. It verifies both signatures before the existing transactional
reservation checks the current applied generation, enrollment, deadline, and
one-use approval. No new challenge, network endpoint, issuer, or signing role
is introduced.

Run `python3 -B -I ansible/roles/gateway-runner/tests/test-platform-customer-gateway.py -v`
with OpenSSH client tools installed. Matching signatures reserve once; the
fixture denies wrong subject, caller, key or audience, expiry, replay across
broker reopen, replaced or withdrawn enrollment, and the deployment key alone.
The fixture models isolated enrollment and uses real signatures; it does not
prove OS isolation, live key custody, a production protocol, or CA issuance.
Attended approval and host acknowledgment remain synthetic.

The disabled [support-session component](../../components/support-session)
adapts the local lease guard from Samuel's
[draft #1571](https://github.com/arcforgelabs/platform/blob/6ef1502b68d7ff527208303714b5ffde1252c8e9/components/support-session/arc-support-lease.py).
It uses a dedicated stock sshd and systemd control group per activation.
The guard must be ready before sshd starts. When the guard stops, systemd
stops sshd and its control group, not the host's shared SSH service.

Use a new, root-owned scope directory under a root-controlled parent for each
activation. The staging owner writes the immutable `lease` (enrollment
revision, grant generation, boot ID, initial and hard BOOTTIME deadlines in
nanoseconds), `applied` (the two revisions), and a reviewed `sshd_config` pinned
to the approved key, account and listener. The staging owner atomically
replaces or removes `applied` on withdrawal. Any missing or changed record
stops the guard. Do not reuse a scope ID or delete its startup marker while
that activation can still be addressed.

Authenticated delivery is off unless a guard unit drop-in sets
`ARC_SUPPORT_PUBLISHER_UID` to a dedicated non-root UID and loads an independent
`host-instance` systemd credential. The existing pinned SSH host apply owner
must supply that credential from outside the scope and publisher's control,
after the [maintained hostname and provider-instance check](../../ansible/playbooks/tasks/roboforge-instance-check.yml).
The credential is the lowercase provider instance UUID and the checked host's
current kernel boot ID, separated by one space and ending in a newline.

The existing `customer-gateway.apply` owner can stage only this credential at
`/run/arc-support-host/host-instance` (root-owned, mode `0600`). It requires a
named reviewed Platform commit with the exact `stage-only` line in
`hosts/prod-gw-TEAM_ID-01/support-host-stage`. Main ships no selection file. If
selected, the job requires the fixed box's own state and the maintained
provider lookup to agree. It uses the existing build transport and strict SSH
pin and runs only the host-credential play after the maintained check. The
playbook refuses ordinary team server apply from stage-only source, including with
an older installed runner. This job does not change any grants or install or
start the support units.

For this mode, prefix the staged `lease` with the same host instance UUID and
the exact scope ID, each followed by a space. The guard checks the independent
pin, its boot, the scope, and the local applied revisions before opening the
socket. The staging owner keeps the scope non-writable by the publisher and
grants its group traversal to the root-owned `in` socket. The publisher UID must
not be the SSH account or be shared with other workloads. The guard uses Linux
`SO_PEERCRED` on a `SOCK_SEQPACKET` socket; the identity fields in a packet do
not authenticate its sender.

Send one packet with the host instance UUID, scope ID, enrollment revision,
grant generation, boot ID and absolute BOOTTIME deadline in nanoseconds,
separated by spaces and ending in a newline. The first valid packet must arrive before the staged
initial cutoff and systemd start timeout. Its deadline cannot exceed that
cutoff. Later deadlines must increase, arrive before the previous cutoff,
and fit both the 27-second freshness cap and the staged hard deadline minus
the teardown allowance. `OK` acknowledges this guard's local acceptance;
`NO` refuses the request. A missing reply is not proof of acceptance. Neither
a file rewrite nor restarting the guard can extend the lease. This local
protocol does not verify the publisher's upstream authorization or attest
the machine. The units have no installer or default listener.

Run `python3 -B components/support-session/test-ssh-cutoff.py -v` in a
disposable Linux environment with stock OpenSSH and a systemd user manager.
The fixture uses test-only host credentials and actual Unix peer credentials.
It checks that a missing or stale pin, a mismatched stage, and a replayed or
invalid renewal cannot start or extend a scope. It demonstrates that an open SSH session survives the original deadline after
renewal. It then checks that enrollment withdrawal kills a detached child
without closing an unrelated session, and that loss of renewal at the renewed
deadline closes a separate session. It does not prove upstream delivery,
authenticated apply staging, or a production teardown SLA.

Before activation: obtain recorded acceptance from the actual grant, issuer
and CA owners; prove every authoritative mutation path participates; verify the
pinned instance and host-applied acknowledgment; and prove grant-to-host
closure under loss, restart and load. Activation and the attended YubiKey step
remain separate. Do not replay the original Console receipt.

### Inactive Staff terminal package

The customer role stages the supervisor, manager, guard and terminal scripts and their unit
templates in the support package directory outside the systemd unit search
path. First setup does not register an operator, open a listener, change a
route or grant privileges. Existing hosts retain their original selection
rules. The credential location matches the independent host identity play.
Matching the file format does not authorize that play on a different host.

The terminal compares the local cloud-init instance, kernel hostname,
Ed25519 public key and boot against the gateway registration before listening
and again before handoff. The provisioning owner must verify local hostname
and instance sources agree with its own observations. A changed boot or host
requires fresh evidence. Keep the machine and operator bindings under root
custody with mode 0400 or 0600. Both must arrive independently of the user
request. Missing enrollment, expired lease or withdrawn decision prevents
handoff. A staged file is never evidence of a working session.
