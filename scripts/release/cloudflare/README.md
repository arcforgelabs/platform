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

1. Obtain the authorized Cloudflare account, image publication route and
   budget. Schedule with Gateway Deploy. Record the exact reviewed commit,
   image provenance and digest in the Deploy record. No account is selected here.
2. After approved publication, compare the registry manifest to the reviewed
   image. Use its full digest-pinned registry reference as the template's
   image value. Leave APPROVED_IMAGE empty until the one check is authorized.
   No routes or public previews. Only the admitted controller may bind the
   private service. A private binding alone is not human approval.
3. For the approved invocation, pin APPROVED_IMAGE to that same reference.
   Call run once from that controller. The fixed object persists a hold before
   start. Internet access stays off. The image command exits after 90 seconds.
   Check status separately for the matching verified result and stopped state.
   A lost reply permits status only. A hold, missing record or mismatched
   digest requires reconciliation. Never reset the object to run again.
4. Withdraw the caller binding and enablement, confirm no active instance,
   reconcile the record and retain evidence before approved resource cleanup.
   Deleting a Durable Object namespace loses its one-use history.

A pass proves only the local plan lifecycle on the installed image. Production
still needs the authenticated GitHub-to-container handoff, exclusion of all
other Console writers, immutable input verification, scoped access outside
the container, existing Staff approval and independent readback. Preserve
the GitHub job identity checks and the current operator path. This check
does not change either path or customer SSH.
