# Private Console connection for #2059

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
