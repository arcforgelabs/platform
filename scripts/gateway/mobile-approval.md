# Mobile gateway approval component

This source is disabled. It has no listener, deployment, credential reader or job executor.
Run the offline checks with `python3 -I scripts/gateway/test-mobile-approval.py`.

## Integration contract

1. Only the installed owner may issue, revoke or claim. Use a new, non-secret journal ID for each invocation. Derive all fields from the admitted job. Bind the full ordered arguments and inputs in the plan digest. Use public correlation labels for owner and session. Never store a cookie or a bearer value in those fields. Set the earliest applicable deadline. The component caps it at five minutes.
2. Keep the SQLite file on private local storage under the owner, with a restrictive umask. Never restore outstanding approvals from backup. Stop on storage failures. Reconcile the owner journal before recovery. Keep history for replay checks. Expiry is checked on access.
3. Serve a bookmarked private origin. Use the verified Staff subject for pending, view and choose. Keep request handles in server session state. Disable caching, framing, referrers and request logging. Enforce same-origin POST and the form token. Do not accept identity or verification flags from form fields.
4. Only an explicit approve choice produces login parameters. Pass them unchanged to a dedicated Staff Keycloak authentication-only client. Use the approved OIDC library with a pinned issuer, fixed callback, session-bound one-time state and PKCE. Require a fresh hardware ceremony with user verification. Validate signature, issuer, audience, authorized party, expiry, subject, nonce and hardware evidence before constructing VerifiedLogin. Reject missing proof. A new token alone cannot establish fresh hardware use. Cancel on failed exchange and revoke temporary credentials on every exit.
5. Claim once under the original job lock after repeating all existing checks. A spent decision cannot resume an uncertain job. Record the execution result separately. Denial or revocation before claim ends the request. Cancel and reconcile before using the existing attended route. SSH sign-in alone never approves a job.

## Before activation

The web adapter, verified Staff exchange and installed job owner still need separate integration and review.
Start with an isolated simulation. Check two approvals in one browser with NFC, denial, expiry, revoked access, callback replay, crash recovery and private audit handling.
Test with Arc and Haven absent. No messaging service is required. Preserve all current owner, review, OpenBao and provider controls.
The #781 device test exercises a different client. A #1676 delivery receipt cannot establish approval.
