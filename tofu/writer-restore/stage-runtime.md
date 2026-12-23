# Recovery worker startup and shutdown

This code is disabled. Only the temporary gateway setup service uses it.
Never include it in a recovery image, normal CI job or customer deployment.

The supervisor launches four isolated processes. Each installed entry point
must bind its own approved implementation before calling stage_runtime.run
with one fixed role. The eight setup channels in stage-channels.md are joined
by two private channels to the watcher. The issuer records session requests
and their results. The owner can only ask whether this attempt was retired.
A separate eleventh channel allows one watcher challenge to the issuer.
All eleven must pass the startup barrier.

The watcher starts monitoring the owner before accepting requests. It must
accept the separate root operator connection only after authenticating the
exact process and the attempt created by the durable reservation. The issuer
serves only this attempt. Never use a new nonce after provisioning. Both
sides limit waits to the time left in the original window.

Closing the operator connection stops new requests before the watcher waits
for the issuer to finish. The watcher releases its lock so that an in-flight
request can receive a refusal and finish. A missing acknowledgement or failed
denial proof leaves the attempt unresolved, even if deletion succeeded.

Deployment still needs trusted executable and account provisioning, a private
operator connection, independent readback and expiry enforcement, and proof
that the service manager will stop the whole group on supervisor loss. Verify
the temporary permission was removed even if setup stopped. No receipt from
these workers proves a host boot or authorises a purchase.
