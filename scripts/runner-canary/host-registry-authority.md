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
