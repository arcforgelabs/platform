# Private Console connection for #2059

**Historical #2059 design.** Do not activate this route or use it for recovery.
Follow [the Console release guide](../../../../docs/releasing.md#publish-console-code-before-v0) for code changes.

These files do not start a service or grant access. The owner must verify the
release and run the broker inside an isolated network namespace. Bind only
its loopback address on port 18259. Limit the dedicated connector locally to
that port and its required Cloudflare connections. Do not use a shared host
network, a public route, a customer connector or SSH.

## Before connecting

1. Check the exact installed owner, available budget and cleanup authority.
   Reserve the release and check for other writers. Pin the reviewed private
   Worker, image digest, live instance and deadline. Refuse unknown evidence.
2. Set up one temporary Tunnel and an HTTP VPC Service for that loopback port.
   Bind only this service as CONSOLE_OWNER. No network binding or public URL.
   Use a private entry point. Never accept a destination from the container.
3. The owner must verify both short-lived certificate pins separately. Use
   unique client and server keys in memory. The server certificate must cover
   console-2059.invalid. Pass the exact peer certificate as the only trust
   root. Never send a private key to the Worker, an image, a log or a receipt.
4. Set STOP_AT_MS from the reviewed deadline. Attach the HTTP intercept before
   starting the single container with enableInternet false. Use the same or an
   earlier deadline for both channels. Call exchange only inside that instance.
   The connector and Worker carry TLS records. The owner must supply a fixed
   handler that checks the job and current journal before each operation.
   Do not expose a general forwarder or allow callers to choose commands.
5. Verify the channel with a nonsecret challenge before sending any inputs.
   Stop on changed evidence or an unexpected response. Never retry a lost write.

## Close

Stop both processes on exit or timeout. Confirm the instance is stopped.
Remove the binding and verify it is gone. Stop the connector, check for zero
connections, remove only the recorded service and tunnel and revoke access.
Verify denial and the absence of the temporary resources before releasing the
hold. Keep the original order for reconciliation on any uncertainty.

## Check locally

From this directory run `python3 -B -m unittest test_channel test_loopback`
and `node --test test_relay.mjs`. These tests use disposable certificates,
loopback and a local substitute for the VPC binding. No Cloudflare calls.

## Stage inputs for release 53078342034

Use only the reviewed engine and the approved archive. Verify the current
private snapshot through the installed reader and Cut.stage. Source checks
the 283 public input hashes and the full staged tree. Pass its header digest
and the two public certificates through the trusted control path. Never
accept a pin from the stream it checks. Keep both endpoint keys in memory.

Use a dedicated, empty, root-owned memory mount with mode 0700. Call receive
only inside that isolated mount after checking the instance, channel and
reservation. Remount the inputs read-only. Drop privileges and check
confinement.current before starting any tool or giving it access. If a step
fails, stop the container and verify removal. Never resume a partial transfer.
These helpers do not install a listener, start a process on the gateway,
change access or enable a deployment.

Run the endpoint tests on Linux with OpenSSL 3 and core dumps disabled.
From this directory run the following command.

```sh
(ulimit -c 0 && python3 -B -m unittest test_endpoint test_bootstrap test_confinement test_inputs)
```
