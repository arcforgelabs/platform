# Registry closure authority

Keep deployment disabled until independent boot qualification. The supervisor and
dispatcher each receive independently provisioned immutable registry pins and
their own empty durable 0700 directory. Protect parent paths against replacement.
A restored volume needs an independent freshness check before any admission.
Never reinitialize the protected directory to recover an interrupted session.

Create a private connected AF_UNIX SOCK_SEQPACKET pair through bind/connect
after separation of writer-supervisor and writer-dispatch. Set SO_PASSCRED
before any traffic. A socketpair created before switching identities fails
the peer check. Do not add a network port or share the normal lease socket.
The supervisor should serve only the original independently admitted peer
process. Enforce process supervision and the 80-second outer limit externally.

Call host_registry_authority.serve(sock, directory, pins, enroll=True) only
for the original enrollment on the supervisor. The supervisor chooses enroll,
never the caller. On the dispatcher, assign a Client(sock, directory, pins)
to host_registry.INSTALLATION for the dedicated one-shot host_registration.serve
call, closing the socket in finally. The authority persists its own reservation
before allowing input and verifies the signed public record before closing it.
The two post-commit checks cover reserve and immediate authenticated load.
An interrupted or malformed session spends the reservation. Do not retry.

Each later bootstrap requires one fresh supervised channel and exactly two host_registry.load calls (before and after binding) with
enroll=False. No read-only session can claim or commit. On either side any
missing evidence, timeout, tamper, identity drift or disconnect requires a
hold and independent reconciliation. A local commit does not prove listener
removal or authorize service activation, purchases or policy changes.

## Connecting the two private processes

The disabled host_registry_pair module provides the authenticated local link.
It never starts a service or decides whether registration is approved. The
independent launcher must provision /run/writer-registration as a new private
directory with mode 2710, owner writer-supervisor and group writer-dispatch,
without extra ACLs. Both processes must see the same directory. Set umask
0077. Give each role its own persistent registry directory named registry
under its normal /var/lib account directory with mode 0700. Never reset these
directories on a later boot.

Keep each account's own primary GID. The existing disabled supervisor template
sets Group=writer-fence and cannot run this adapter unchanged. Keep the
enrollment pair separate from the usual supervisor and its fence socket.

Pass a Peer with the original peer PID and retained non-inheritable pidfd to
each new single-threaded process. Start both with independent approved pins.
The supervisor calls supervise with enroll=True and signals readiness through
the launcher's private pipe only after binding. The dispatcher calls register
once after readiness. A successful enrollment requires clean exit of both
processes and the same authenticated digest on both sides. A later dispatcher
bootstrap calls bind with a fresh pair and enroll=False on the supervisor.
Keep each process under the external deadline and require independent proof
of closure and freshness before enabling work. Never start a listener after
an error, a timeout, a missing receipt or a mismatched digest.

The socket crosses the two local network namespaces without exposing an IP
port. The Windows connection still needs the original approved private path,
independently verified host and client certificates and exact device check.
This module does not lift shields-up, provision TLS, sign a setup list,
enable a unit or grant authority.

### Parent for initial enrollment

host_registry_launch is disabled source. Run only in a fresh, dedicated
secret-free root process under an independently enforced 80-second service
limit. Require a protected empty /var/lib/writer-enrollment directory with
mode 0700, independent freshness evidence and the original Windows signer.
Do not fork an existing credential holder. The signed Windows record supplies
the five job IDs. Both children verify the signature and pinned fields before
commit. Require both peer receipts and call closed with their exact matching
digest before any later bootstrap. No partial receipt or failed child allows
a retry. No active listener or boot unit is added by this change.
