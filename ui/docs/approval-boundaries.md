# Console approval boundaries

These are Platform controls, not stock OpenClaw controls.
This source change does not deploy them.

## Ordinary Staff work

Organisation rename uses PUT /api/staff/accounts/:id/name.
The Worker reads the Staff role from Keycloak on every call.
Only a Staff admin can rename an organisation.
The customer Owner/Admin route keeps its existing rule.
Both routes accept a display name only.
Neither route changes an alias, owner, permissions or billing.
The origin guard, name checks and actor audit remain in place.
The old Staff high rename route is removed.

Request intake already uses the ordinary Staff route (PR #2055).
This change does not duplicate or weaken the actual-build gate.

## Protected Staff writes

Before a protected write, the browser checks GET /api/staff/high/session.
This read checks the high audience, live Staff-admin role, method and original sign-in time.
It returns JSON with no redirect and no cache.
An opaque manual redirect at this fixed endpoint offers a safe sign-in check.
It does not prove a key fault, so that link does not claim one.
No write was sent.
A Worker response of 403 with step-up needed also proves a missing step-up.
A fetch TypeError alone never proves an authentication failure.

A failed session check says that no action was sent.
A connection fault after sending the write says that the result is unknown.
A successful HTTP status with an unreadable or malformed result also remains unknown.
The shared write reader no longer returns fake success for a failed JSON read.
Explicit no-content success (204 or 205) still needs no JSON body.
The browser does not replay the write or turn that fault into a key prompt.
Read the account, order or action state before any retry.
A successful later sign-in does not prove that the first write failed.
The session check does not grant authority to a later write.
Every write still passes all Worker checks itself.

## Customer deletion

The Staff-only Access app never covers customer /api/high.
The legacy Access-only deletion path is closed, not given a weaker factor rule.
Enabling box_removals now requires console_signin and order_db_bound.
It no longer requires staff_step_up.
Without the customer flow, both the Worker and the stack refuse deletion.
This avoids creating another identity provider or an unproved Access freshness rule.

The supported customer flow already requests prompt=login from Keycloak.
The customer uses their own account factor rule, not Staff password-and-key policy.
The Worker still requires a genuine sign-in within ten minutes.
Only the Owner can request deletion.
The exact box ID must match.
The runner rechecks ownership, order and subscription before effect.

Defaults remain console_signin=false and box_removals=false.
Live flag values were not checked.
If an installation uses legacy deletion, review its migration before release.
Deploy the customer sign-in client before enabling console_signin.
Follow the Console stack sign-in runbook and the existing runner readiness checks.
A release must not silently turn on deletion or customer sign-in.

## Recent strong-event reuse: bounded design, not enabled

### Existing options checked

Keycloak has a maintained step-up mechanism: shared Level of Authentication (LoA)
conditions with Max Age and a client-requested or default authentication level.
See [Keycloak step-up flow](https://www.keycloak.org/docs/latest/server_admin/index.html#_step-up-flow).
Its guide says that a valid existing level can avoid repeat factors.
It also warns that levels must mean the same thing across clients.
Clients must check the resulting authentication level, not trust request parameters.

[Cloudflare generic OIDC](https://developers.cloudflare.com/cloudflare-one/integrations/identity-providers/generic-oidc/)
supports custom claims and a separate Access application audience.
That connector guide does not prove our required cross-client strong-event timing.
An Access session lifetime or token issue time is not the original sign-in time.

### Exact technical gap

The normal browser flow and dedicated Staff flow do not share a defined strong LoA.
Normal AMR references have a 36,000-second maximum age (signin-rules.tf).
Staff references have a 900-second maximum age (step-up.tf).
An AMR list has no per-method timestamps.
Combining a recent password auth_time with an older hwk reference could accept an old key event.
Adding a cookie execution to the Staff flow therefore does not prove fresh strong authentication.
The current dedicated flow has no cookie execution and remains unchanged.

There is no verified contract on the pinned Keycloak 26.8.1 and deployed Access pair
that a reused hardware level preserves its original event time in keycloak_auth_time,
that a fresh password cannot refresh an old hardware level,
and that Access carries the resulting strong level and original timestamp into the high audience.
The reported missing keycloak_auth_time also needs real provider readback.
More key touches cannot fix a missing claim.
No live provider or credentials were used for this source task.

### Candidate and acceptance

Use Keycloak's built-in LoA flow, not a custom approval store.
Define one strong hwk level across normal and Staff clients.
Require that level on the Staff client and verify it in the Worker.
Keep the separate high audience, hwk proof and original-time checks.
Limit reuse to the existing 15-minute window; do not use token iat for freshness.
Do not enable reuse until a pinned-provider test proves all of these cases:

- A normal fresh strong sign-in obtains the high audience without repeat password or key.
- Reuse preserves the original strong-event time; token renewal cannot extend it.
- A fresh password plus an expired hwk reference cannot qualify.
- An OTP-only sign-in must supply the existing hardware factor.
- A missing hardware credential cannot register a new key during step-up.
- Missing, malformed, future or expired timing claims fail closed.
- An ordinary audience never authorizes a protected write, even with strong claims.
- Removed Staff roles fail immediately, including after strong-event reuse.
- User-edited ACR parameters cannot lower the required level.
- Expiry asks only for the factors needed to restore the required level.

The provider owner must prove these cases with synthetic accounts on the pinned pair.
Then add stack configuration and Worker claim tests against the observed contract.
Until then, retain the current dedicated flow and fail-closed gates.
This is a bounded pending provider-proof item, not a new human approval requirement.
