# c235hc support pilot: trust and grant ordering

Decision packet for [#1534](https://github.com/arcforgelabs/platform/issues/1534).
Proposed, not approved for installation or use. This change has no production
entry point. The existing human support, build and deployment paths stay intact.

## Trust decision

| Field | Proposed contract |
| --- | --- |
| Workload subject | `arc-support-c235hc-inspect`, issued only to the isolated Arc inspection client. Bind the subject to its enrollment, not to a caller-supplied label or the general Arc agent. |
| Attestation audience | Exact `arcforge:platform:support-pilot:c235hc`; the approval/signing broker is the only relying party. Require the designated issuer, exact subject and audience, freshness, and proof tied to this operation and its ephemeral public key. |
| Signer and host trust | A dedicated, default-off OpenBao pilot CA and fixed signing role. Only the broker may invoke it. Only the pinned c235hc instance's pilot inspection account accepts that CA. No use of the Cloudflare human CA or the deployment operator CA. |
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

The disabled [support-session component](../../components/support-session)
adapts the local lease guard from Samuel's
[draft #1571](https://github.com/arcforgelabs/platform/blob/6ef1502b68d7ff527208303714b5ffde1252c8e9/components/support-session/arc-support-lease.py).
It uses a dedicated stock sshd and systemd control group per activation.
The guard must be ready before sshd starts. When the guard stops, systemd
stops sshd and its control group, not the host's shared SSH service.

A future authenticated host publisher must use a new, private root-owned scope
directory for each activation. It stages an immutable `lease` (enrollment
revision, grant generation, boot ID, soft and hard BOOTTIME deadlines in
nanoseconds), an `applied` record (the two revisions), and a reviewed
`sshd_config` pinned to the approved key, account and listener. Each state
record is one space-separated, newline-terminated line. On withdrawal the
publisher must invalidate `applied` by atomic replacement or removal before
releasing the scope. Never reuse a revoked scope ID. The guard closes the
scope on a missing, changed, or mismatched record; writing a later deadline is
not renewal. These units have no installer, default listener or activation
path.

Run `python3 -B components/support-session/test-ssh-cutoff.py -v` on a
disposable Linux environment with stock OpenSSH and a systemd user manager.
The fixture changes enrollment while leaving the grant unchanged; it verifies
that the SSH client and a detached child stop while a separate connection still
responds. It also checks refusal to start a fresh listener with a later lease
for the revoked enrollment. The fixture stands in for the publisher; it does
not prove authenticated renewal, apply delivery, or a production teardown SLA.

Before activation: obtain recorded acceptance from the actual grant, issuer
and CA owners; prove every authoritative mutation path participates; verify the
pinned instance and host-applied acknowledgment; and prove grant-to-host
closure under loss, restart and load. Activation and the attended YubiKey step
remain separate. Do not replay the original Console receipt.
