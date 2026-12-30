# Console container compatibility check

This is the first Cloudflare execution check for #2059. It has no HTTP handler,
credential bindings, production workflow, release authority or customer files.
The only operation uses the existing Console Plan class and OpenTofu 1.13.1
against an empty local directory. It checks the sealed anonymous plan, applies
one local output, reads the state and checks cleanup. No external providers run.

From the repository root on Linux with the reviewed amd64 OpenTofu binary at
/usr/bin/tofu and the pinned Python base already cached, run

    scripts/release/cloudflare/build
    node --test scripts/release/cloudflare/test.mjs

The build stages only named files and prints a local image ID. This is not the
registry manifest digest. The local process has no network, a read-only image
and temporary scratch. The Cloudflare runtime has different isolation rules.
Treat every process in the container as privileged. Do not add provider grants,
customer inputs or a general command handler to this check.

## One private check after approval

Use the attended owner route only. Keep the fixed Worker, Workflow and
container application separate from Console. No user-facing HTTP handler,
public preview, cron, route, production binding or API key belongs here.

1. Confirm the reviewed source, CI, account, quota and budget with Gateway
   Deploy. Check that the names in the template and the image tag are unused.
   Stop on an existing resource or missing authority. The initial Worker
   requires product-level creation rights. Use the existing owner for that
   action. Never give that role to this image or a CI job.
2. From an isolated operator workspace, use Podman to export the exact
   tested image with `push --format v2s2 --compress --compression-format gzip`
   to a fresh local `dir:` destination. Run
   `python3 -IB verify-image.py DIRECTORY sha256:LOCAL_IMAGE_ID` before
   publication. Retain the manifest digest and byte count in the order.
   Verify the reviewed image ID independently. The export check verifies
   blob integrity and the size limit, not provenance.
3. Publish only the exact image to the account's private registry under
   `console-compatibility-2059` with a unique reviewed tag. Use the attended
   publisher and short-lived private registry access. Never log credentials
   or grant public library access. Compare the pushed digest and independent
   registry readback to the local manifest. Stop on any difference.
4. Render the template in private scratch. Set both image references to
   the same full account registry reference with the verified digest.
   Set CHECK_ID to a fresh 32-character lowercase hexadecimal identifier
   recorded in the order and START_BEFORE to a decimal Unix timestamp
   at most 15 minutes ahead. These are public routing values. The operator
   authenticates via Cloudflare, never via the identifier. Verify the
   installed bindings, no public routes, exact image and deadline.
5. The authenticated Workflows API is the only intended caller. For
   `console-compatibility-2059` trigger one `run-<CHECK_ID>` instance
   without parameters. Use the exact ID when describing the result. Only
   a matching verified receipt and confirmed stop count as success.
   The fixed object persists a hold before start. Internet is off.
   The container entry process exits after 90 seconds. Step retries are off.
6. Check the separate `status-<CHECK_ID>` instance and Cloudflare instance
   inventory. Status reads cannot start a container. A lost response allows
   readback only. Missing evidence, drift or incomplete shutdown requires
   reconciliation. Never reset the object or retry the run.
7. Preserve the evidence outside the Worker. Withdraw the start window,
   verify zero running instances, retire only the new workflow and Worker,
   and remove only the new application and image after checking references.
   Verify absence and release the temporary publisher. Do not remove the
   one-use record until the external journal prevents replay.

A pass proves only the local plan lifecycle on the installed image. Production
still needs the authenticated GitHub-to-container handoff, exclusion of all
other Console writers, immutable input verification, scoped access outside
the container, existing Staff approval and independent readback. Preserve
the GitHub job identity checks and the current operator path. This check
does not change either path or customer SSH.
