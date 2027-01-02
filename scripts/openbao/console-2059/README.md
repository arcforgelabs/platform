# Console approval receiver for #2059

**Historical #2059 design.** Do not activate this route or use it for recovery.
Follow [the Console release guide](../../../docs/releasing.md#publish-console-code-before-v0) for code changes.

These modules have no installed entry point. Never load them from a
release archive or accept an approval, token, callback or path from a runner.
The trusted owner must load the pinned receiver, release and runner-canary
libraries together. Keep Staff active. No access is enabled by this directory.

## Exact decision

1. Verify the installed owner, encrypted state, live release, inventory,
   budget and exclusive reservation. Independently verify the image and
   container instance. Hold competing writers through closure. Register
   the actual sealed plan and its private review in the Console journal.
2. Use a new Staff mount named jwt-console-2059 with the reviewed local
   ES256 pins and issuer, no discovery or default role and only the
   console-2059 role. Render the template with role_for_review using the
   independently enrolled subject. Never install the placeholder. Verify
   effective permissions, the hardware flow and sole self-revocation policy.
   This is separate from the GitHub login. No recovery or shared grants.
3. Use Decision.request once on this host. Its owner must authenticate
   the saved plan and compare the exact private review before showing the
   operation, summary, source, state, scope, plan, deadline and Staff link
   privately. Keep tokens, link and plan out of receipts. Verify revocation
   through the independent audit record. Reconcile any lost response.
4. The trusted publisher must check the protected workflow, actual dispatch
   inputs and reviewer independently. Use proof_setup.review only for its
   one waiting job. Check the returned trust settings against live inventory.
   Use the dedicated generated audience. Never grant other tags or scopes.
   Publish the single proof after approval. Within 60 seconds compare the
   reported digest to the original challenge in the same container session.
5. Supply Decision.verify_start to Journal on the same process. The owner's
   matches_start must check the recorded binding, original request, subject,
   boot and session, live instance, deployment, plan, lease and current state
   under that transaction. It must never open a nested transaction. No network
   waits in this step. Return only the verified delivery from private memory.
   Only a successful durable commit permits a start. Never retry a lost start.

## Retirement

On every exit retain the order until the independent reader verifies actual
state, shutdown and access denial. Remove the exact job settings, device,
trust relationship, proof, temporary roles and mounts after checking for
unrelated use. Clear the temporary Staff client by its separate attended
procedure. Preserve all other access and the original signed evidence.
A missing observation or a partially removed grant keeps the order held.

Run the offline tests from the repository root with
`python3 -IB scripts/openbao/console-2059/test_receiver.py`.
The fixtures use synthetic responses and the real local journal.
