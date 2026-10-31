# Staff admin authorization — proposed correction

Related: platform#418, #422, #385. Status: design for review, not implemented or
approved for activation. This changes neither the existing realm nor its clients.
Keep the staff-admin activation and #463 replay holds.

## Outcome and current defect

One freshly authenticated YubiKey approval authorizes one bounded operator batch
for at most 900 seconds. The gateway holds no standing Keycloak admin credential.
Clearing authorization must end its server-side usefulness, not only remove a
local env line. Sign-in for ordinary staff and OpenBao's separate JWT client are
outside this change.

At main 0fcff575, tofu/staff-keycloak/admin.tf enables the public tofu-admin device
grant and only sets access_token_lifespan=900. scripts/staff-keycloak/admin-token.py
polls that grant; --clear only calls write_token(None). Therefore:

- D-1: a valid device approval can authorize an attacker's polling client.
- D-2: source does not enforce a firm 15-minute authorization limit. Actual refresh
  issuance/extension has not been measured; do not claim a proven live exploit.
- D-3: deleting the env line does not demonstrate rejection of a retained bearer.

## One owner and target flow

Keep admin-token.py as the helper owner and admin.tf as the client owner. Replace,
not supplement, the device grant. No standing service account, shared client secret,
new identity provider, custom token broker, or browser extension is introduced.

1. The existing reviewed operator route starts the root-owned helper on the
   gateway. It binds only 127.0.0.1:49387 at /staff-admin/callback before starting
   authentication; an occupied port aborts, never adopts another listener.
2. An authenticated SSH local forward binds that same port on the operator's
   workstation to the gateway loopback listener. The normal system browser on
   that workstation performs WebAuthn; do not depend on embedded Linux WebKit
   passkey support. This is a proposed use of the existing authorized route,
   not approval to create a tunnel or widen SSH access now.
3. Register exactly http://127.0.0.1:49387/staff-admin/callback for the public
   native helper. No wildcard, alternate hostname, web origin or caller-supplied
   redirect is accepted. HTTP is loopback only; the issuer/token endpoints keep
   their existing verified HTTPS/tailnet identity. Refuse an untrusted proxy,
   TLS bypass, dynamic issuer or arbitrary URL from the caller.
4. Generate independent cryptographic state, OIDC nonce and PKCE verifier with
   at least 256 bits of randomness per attempt. Require S256 in the client, not
   just in the request. Bind state to that helper instance, callback and issuer.
   Request prompt=login and max_age=0; retain the required passkey-only browser
   flow without cookie/password fallback. Validate returned issuer, nonce,
   audience, authentication time and token expiry through the supported OIDC
   validation path, not by decoding an unverified JWT.
5. Accept one correct callback and exchange its code once. Reject wrong/missing
   state, duplicate parameters, changed callback/issuer, unexpected method/path,
   replay, timeout and cancelled sign-in before writing any credential. Close
   the listener/forward on every terminal path. Never print codes, verifier,
   tokens or callback query strings; callback pages contain only a generic result.
6. Preserve other env entries using the existing private-file placement owner.
   Before implementation, repair its unsafe fixed .tmp/symlink and concurrent
   write behavior through that owner rather than adding a second token store.
   Persist only the short-lived token and minimal non-secret lifecycle metadata
   needed to identify this authorization (issuer, client, subject/session id,
   issued/expiry time); directory root0700, file root0600, no logs/argv/state.
   No stored refresh or offline token is permitted.

PKCE binds a stolen code to its initiating helper; it does not make arbitrary
public-client requests trustworthy. A fixed callback under the operator's local
control, state binding and a fresh passkey flow are separate required controls.
A compromised workstation or gateway root is outside this protection boundary.

## Server-enforced lifetime

Use the existing Keycloak provider 5.10.0 and server 26.8.1 ownership. Required
client configuration for the implementation PR:

| Control | Required target |
|---|---|
| Standard authorization code flow | enabled |
| Device, implicit, direct-password, service-account and token-exchange grants | disabled |
| PKCE | S256 required |
| Access token lifespan | no more than 900 seconds |
| Client session max and idle | explicit no more than 900 seconds; not realm-default inheritance |
| Refresh tokens | use_refresh_tokens=false; verify server response omits them |
| Offline access | absent from this client's default/optional scopes and effective role scope |
| Browser authentication | existing required YubiKey-only flow, fresh verification |

Read back effective settings after a separately approved apply. Provider schema
availability is not proof of server enforcement; its client-session documentation
has confusing offline wording, so inspect the stored client attributes and test
actual expiry instead of trusting an attribute's name. A helper-side timer alone
cannot enforce D-2, and a client-session max alone is not a substitute for bounding
an already issued JWT's exp. Reject responses with unexpected refresh/offline
credentials, wrong issuer/audience or lifetime above the limit.

## Clear and failure contract

--clear uses the recorded authorization/session identity to request termination of
that exact server session through Keycloak's supported endpoint using the current
short-lived authorization. Do not add a permanent privileged revoker, revoke all
sessions of a user, or broaden the client's admin role merely for cleanup. Verify
that the session belongs to the expected subject/client before termination.

A logout HTTP success, an inactive introspection answer and local deletion are
not interchangeable with rejection by the actual Keycloak Admin REST consumer.
An independently validated JWT can remain accepted after logout. Therefore the
implementation's acceptance gate must retain a copy and demonstrate refusal at
the real admin endpoint after clearing, before reporting authorization ended.
The design does not assert that session deletion alone achieves that on 26.8.1.

On network/permission/verification failure, remove the local usable token, return
nonzero, retain only non-secret revocation context, and report "local token
removed; server invalidation unverified; authorization may remain until expiry".
Never claim early revocation. Do not silently replace exact-session termination
with a realm/user/client-wide not-before change. If the pinned server cannot
invalidate the retained admin bearer within the agreed bound, D-3 and activation
remain blocked for Samuel/Ark's explicit design decision; no new broker is implied.

## Proof and complete cutover

Offline implementation tests belong to the helper's existing boundary, one owner
per contract: code/callback/state replay rejection; no token/file mutation on
bad or cancelled authorization; atomic private placement preserving other keys;
clear success/failure classification and process/listener cleanup. Synthetic
transport cannot prove server expiry, WebAuthn or actual bearer invalidation.

Before activation, in an approved isolated 26.8.1 server with real client config:

1. Existing browser SSO must not skip a new PIN/touch. Refuse unapproved
   authenticators; verify intended YubiKey identity/attestation policy remains.
2. Stolen/replayed code and wrong verifier/state/callback must fail. No device,
   password, implicit, service-account or token-exchange backdoor may remain.
3. Capture response metadata without token values: no refresh/offline token;
   effective access/session deadlines bounded by 900 seconds. Retained bearer
   rejected by Admin REST after expiry; retrying an old authorization requires
   another fresh authentication, not an extended SSO authorization.
4. Retain a bearer in memory, clear, then retry the same benign Admin REST read.
   Prove rejection, including another server instance if deployed clustered.
   Exercise failed termination and expired-token cleanup without false success.
5. Prove cold-start/interrupt cleanup, token absence between batches, actual
   platform-tofu/kc_admin.py consumption and unchanged ordinary staff sign-in.

Record exact source, server/provider versions, settings and observed outcomes on
#422/#385. Then, in one implementation cutover, migrate wrapper/callers/runbook,
remove device polling and obsolete instructions/tests, and keep one helper/client
owner. Re-read source membership before installing the helper. Protected merge,
client apply, host role, authentication and live proof each retain their approval
and Deploy gates; no one blanket go covers them.

Rollback: stop new admin authorizations and retain the hold; do not automatically
restore the phishable device grant or any standing bootstrap credential. Recovery
is the separately approved Google Cloud/operator recovery procedure, not the
retired Vultr-console description.

## Evidence and limits of this proposal

This document was checked against current source and the versioned public
references below. No client was created/changed, no browser authentication/token
request occurred, and no source runtime behavior or server acceptance gate passed
as a result of this document. Root trust, callback forward availability, supported
session endpoint authorization and retained-token invalidation remain to prove.

- [Keycloak 26.8.1 administration guide](https://www.keycloak.org/docs/26.8.1/server_admin/index.html): OIDC flows, PKCE, timeouts, offline access, compromised tokens.
- [Provider 5.10.0 client schema](https://github.com/keycloak/terraform-provider-keycloak/blob/v5.10.0/provider/resource_keycloak_openid_client.go): PKCE, use_refresh_tokens and client-session fields.
- [Provider 5.10.0 client reference](https://github.com/keycloak/terraform-provider-keycloak/blob/v5.10.0/docs/resources/openid_client.md).
- [RFC8252 native-app loopback redirects](https://www.rfc-editor.org/rfc/rfc8252#section-7.3).
- [RFC7636 PKCE](https://www.rfc-editor.org/rfc/rfc7636).
