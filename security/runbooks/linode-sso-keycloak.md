# Runbook: Linode (Akamai Cloud) sign-in through Keycloak with a YubiKey

> For Linode SSO, consult the [Cloudflare Access change record and recovery steps](linode-sso-access.md) before using the historical Keycloak instructions below.

Status: PLAN, not run. Every Linode API call below needs Samuel's go first.
Tracking issue: #21. Where to pick up: [`handovers/linode-sso-keycloak.md`](../handovers/linode-sso-keycloak.md).
Goal: no person reaches Cloud Manager (and so Weblish, root password reset, rescue mode) without a YubiKey touch.
Background: Linode has no security key support of its own. Its two-factor is time codes only, and Google sign-in turns it off.
Akamai Cloud SAML single sign-on has been generally available since 20 Jul 2026.

## Shape
```
You + YubiKey ──touch──> Keycloak (staff realm) ──signed SAML assertion via your browser──> login.linode.com ──> Cloud Manager
Emergency user (excluded, password + time codes, sealed) ───────────────────────────────> Cloud Manager
Hardware SSH key (touch) ──> Lish SSH gateway (keys only)      <- not affected by single sign-on
Linode /account/events + /account/logins and Keycloak events ──> Grafana alert
```
- SAML here is front channel: the browser carries the assertion. Linode never calls Keycloak. So the staff Keycloak can stay on Tailscale only.
- Hosting: DECIDED 26 Oct 2026 (Samuel). A separate small staff Keycloak, reachable only over Tailscale. Not the customer Keycloak engine, and not on the Linodes it guards.
- The host is outside this Linode account, because this Keycloak guards every Linode in it. It is not the OpenBao host. Keycloak boot secrets stay in a runtime file, so Keycloak starts without OpenBao.
- The same Keycloak also signs people in to OpenBao (OIDC client `openbao`). See the OpenBao plan.
- The relying party ID and the metadata URLs use the Tailscale host name. The browser that signs in must be on Tailscale.

## Step 0. Before anything (no Linode change)
1. Keycloak admin console itself: WebAuthn required for every admin, no other admin login. The Keycloak admin becomes a root door.
2. Two YubiKeys per person. One daily, one in a safe.
3. Decide the emergency users (step 4) and set up their mailboxes first.

## Step 1. Keycloak realm and users
- Realm: `staff` (never the customer realm).
- Users: email must equal the Linode user's email exactly. Email verified on.
- Realm settings > Login: no self registration, no "forgot password" (recovery goes through the emergency account).

## Step 2. WebAuthn policy (Authentication > Policies > Webauthn Passwordless Policy)
| Setting | Value | Why |
|---|---|---|
| Relying party ID | the staff Keycloak host name | binds keys to this host |
| Signature algorithms | ES256, EdDSA | YubiKey 5 types |
| Attestation conveyance | direct | lets Keycloak check the key model |
| Authenticator attachment | cross-platform | hardware key, not a laptop passkey |
| Require discoverable credential | Yes | key holds the user, no password |
| User verification requirement | required | YubiKey PIN plus touch |
| Acceptable AAGUIDs | YubiKey 5 series AAGUIDs only | stops synced phone or browser passkeys |

Register both YubiKeys for each user (Account console > Signing in > Passkey).

## Step 3. Authentication flow `linode-browser`
Duplicate "browser" then make it:
1. Username Form (or skip with passwordless discoverable login).
2. WebAuthn Passwordless Authenticator: REQUIRED.
3. Remove the Cookie step, Identity Provider Redirector, OTP and any "conditional" branches.

Removing Cookie means each Linode sign-in asks for a fresh touch even when you have a Keycloak session. Test this; it is the point of the flow.

## Step 4. SAML client for Linode (Clients > Import client)
Import `https://login.linode.com/saml/sp/metadata`, or set by hand:
| Field | Value |
|---|---|
| Client ID (SP entity ID) | `https://login.linode.com/saml/sp` |
| Valid redirect URIs / Assertion Consumer Service POST binding URL | `https://login.linode.com/saml/sp/login/acs` |
| Name ID format | email |
| Force name ID format | On |
| Sign assertions | On (Akamai requires signed assertions) |
| Sign documents | On |
| Signature algorithm | RSA_SHA256 |
| Force POST binding | On |
| Client signature required | match the SP metadata (Off if it has no signing key) |
| Front channel logout | Off unless the metadata lists a logout URL |
| Advanced > Authentication flow overrides > Browser flow | `linode-browser` |
| Advanced > Assertion lifespan | 5 minutes |
| Advanced > Client session idle / max | short, for example 15 min / 1 h |

Unknown: whether Cloud Manager honours the SAML session end time. Cloud Manager may keep its own session after the assertion. Test and record it here.

Export the realm SAML metadata: `https://<keycloak>/realms/staff/protocol/saml/descriptor`.

## Step 5. Emergency users (Linode side, with Samuel's go)
- One or two Linode users, for example `breakglass-1`, unrestricted (account admin).
- Cloud Manager login (not Google), 32+ character password split in two halves, time-code two-factor, seed stored offline.
- Email on a separate mailbox that only Samuel can open.
- Alert on every sign-in by these users.
- Linode cannot ask these users for a YubiKey. Time codes are the best Linode offers.

## Step 6. Linode identity provider configuration (Linode API, with Samuel's go)
Use a short-lived personal access token with account read/write. Delete it after.
1. Create the identity provider configuration from the Keycloak metadata with `enforce` false. Keep the returned `id`.
   - Identity element: Name ID.
   - At least one certificate: the Keycloak realm signing certificate.
2. Included users: put only Samuel's username. Sign in to Cloud Manager in a private window. Expect the redirect to Keycloak and a YubiKey prompt.
3. Excluded users: put the emergency usernames. Sign in as each one to prove the bypass works.
4. Enforce: update the configuration with `enforce` true.
5. Prove: a Google sign-in for an enforced user fails. Keycloak sign-in with a YubiKey works. An emergency user still works.

Docs: https://techdocs.akamai.com/linode-api/reference/configure-sso-login and https://techdocs.akamai.com/cloud-computing/docs/single-sign-on-cm

## Step 7. Alerts
- Linode: read `/account/logins` and `/account/events` every few minutes with a read-only token. Alert on: emergency user sign-in, sign-in from a new address, `password_reset`, rescue boot, rebuild, `lish_boot`, user and grant changes.
- Keycloak: enable login and admin events for realm `staff`. Alert on WebAuthn registration, failed logins and admin changes.
- Send all alerts to Grafana Cloud.

## Step 8. Things single sign-on does not fix
- An open Cloud Manager session needs no further touch. Keep sessions short.
- Personal access tokens skip sign-in. A token with Linode write rights can reset root and boot rescue. Keep tokens short-lived and narrow.
- The Lish SSH gateway uses SSH keys. Keep Lish mode "keys only" with a hardware key, or off.
- Akamai staff can reach the hardware.

## Rotation and failure
- Keycloak key rotation: add the new certificate to the Linode configuration BEFORE Keycloak starts signing with it, then remove the old one.
- Keycloak down or Tailscale down: use an emergency user. Then fix Keycloak.
- Lost YubiKey: use the spare key, then remove the lost key's credential in Keycloak.
- Rollback: set `enforce` false (from an emergency user if needed).
