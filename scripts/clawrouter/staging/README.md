# Claw Router staging · #2377

Run **Claw Router staging** manually on main. This secretless build pins upstream v0.6.0 and applies the staging Haiku patch and disables direct Google Vertex key import and assertion signing. OpenRouter handles the existing replay. The [Bedrock AU provider](../bedrock-au.md) is compiled without credentials. The dashboard stays read-only. A staging source PR checks the candidate without publishing it. Only a manual dispatch from main produces a release artifact. The Worker uses the canonical worker/index.ts entry with large HTTP disabled. No container, runtime image or associated billing is required. The artifact expires in one day. The normal release build stays separate. No inference, deployments, subscriptions or billing events run on dispatch.

## Operator sequence

1. Review the exact source commit, artifact and digest. Compare source.txt to that commit and independently check SHA256SUMS. Stage only the reviewed index.js under tofu/clawrouter-staging/bundle. Never substitute a workstation build.
2. Use the reviewed gateway route and a deployment journal. The gateway needs a separately admitted staging plan and apply job. Provision only the new state bucket in bootstrap, then an isolated state key and scoped credentials. No production router import or inherited environment. Reject plans that touch other resources. Shared account usage draws on shared quotas.
3. From the staff network pin the public ES256 signing key from the staff realm discovery JWKS as staff_public_key (kid, x, y). Set reviewed_sha256 to the reviewed digest. Apply with serve_dashboard off first. Check separate KV, SQLite classes and usage queues, workers.dev and previews disabled, no content archive binding and no vendor keys. Repeat the plan to check for drift.
4. Enable clawrouter_staging_enabled through the staff realm owner. Verify only the dedicated public PKCE client, audience, holder claim and scopes change. Apply serve_dashboard only after confirming the hostname is free. On staff sign-in the browser contacts the private issuer directly. The security key is required by the bound staff flow. Only the signed subject matching the named holder can read status. Never expose the private issuer to the internet.
5. Visit https://clawrouter-staging.arcforge.au/dashboard from the staff network. Verify the displayed version and hash. Check browser private network permissions and token exchange. Test wrong account, expired token and direct admin denial. The sign-in shell contains no account data. Only the status read is exposed. Real inference needs a separate reviewed synthetic-only runner. No proxy, customer or admin routes are published.
6. To withdraw access, disable the staging hostname, then disable the dedicated client. Keep state. Re-pin public keys on rotation. Do not roll back Durable Object schemas with an older release.

## Local proof

Use Node 24 and run node --test scripts/clawrouter/staging/test.mjs. Set TEST_WRAPPED to a file URL for the wrapped bundle to exercise the router health handler. The tests use ephemeral signing keys. They do not establish a live login.

## Additional Workspace status path

The existing dashboard and Staff /status route stay available. The additional /workspace path remains closed while workspace.json contains null. Create the dedicated Access app through tofu/clawrouter-access first. Verify the user through an independent Cloudflare identity readback. Commit only the staging app aud and subjectHash (SHA-256 lower hex of the exact UTF-8 Access subject) as a reviewed JSON object. Never auto-enrol a visitor. Never reuse the Console audience.

Build from merged source and follow the artifact controls above. An existing Worker needs a separately admitted update and rollback before deployment. Do not replace the Worker or its state to work around a refused update. Review the exact domain change separately. Verify the owner sees only status, the old Staff route still works, the assertion is at most five minutes old and denied requests never reach the router. After five minutes start a fresh private session. To roll back, restore the prior approved bundle with the same storage schema and confirm Workspace status is unavailable before removing its Access app. Keep the old Staff route.
