# Handover: Linode sign-in through a staff Keycloak with a YubiKey

> For Linode SSO, consult the [Cloudflare Access change record and recovery steps](../runbooks/linode-sso-access.md) before using the historical Keycloak instructions below.

Written 26 Oct 2026, updated 29 Oct 2026. For whichever agent or person builds it next.
Owner and approver: Samuel (GitHub `IAMSamuelRodda`).
Full runbook: [`runbooks/linode-sso-keycloak.md`](../runbooks/linode-sso-keycloak.md).
Tracking issue: https://github.com/arcforgelabs/security/issues/21

## 0. Where to pick up
State on 29 Oct 2026:
| Item | State |
|---|---|
| Research (what Linode can and cannot lock) | Done. Summary in section 1. |
| Decisions (Keycloak, separate staff instance, Tailscale only) | Done. Section 2. |
| Plan and runbook | Done. `runbooks/linode-sso-keycloak.md`. |
| Staff Keycloak host | Not started. No host exists yet. |
| Keycloak realm, passkey policy, flow, SAML client | Not started. |
| Linode emergency users, identity provider configuration, enforce | Not started. Each step needs Samuel's go. |
| Alerts | Not started. |
| Google security key only (two YubiKeys, no text message or phone prompt) | Done by Samuel (confirmed 29 Oct 2026). |
| Lish "keys only" | Set by Samuel (screenshot, 29 Oct 2026). The Lish key list is empty, so Lish over SSH cannot be used at all. Weblish in Cloud Manager is the only console path. To use Lish SSH as break-glass, add a hardware (YubiKey) SSH key to the list and test it. |

Start here:
1. Read sections 1 to 3. Do not reopen the decisions in section 2.
2. Check that the OpenBao work agrees with section 8. Ask Samuel about any conflict before you build.
3. Do section 4, steps A to C. These need no approval, because nothing at Linode changes.
4. Ask Samuel for his go before each item in step D.
5. Run the acceptance tests in section 5 and record the results on the tracking issue.

## 1. Why
- Today, Samuel signs in to Linode Cloud Manager with Google. A live Google session opens Cloud Manager and asks for no YubiKey.
- Cloud Manager access gives root on every Linode: the Weblish console, "Reset root password" and "Rescue mode". Lish settings cannot close these paths.
- Linode has no security key support of its own. Its two-factor uses time codes only, and Google sign-in turns it off.
- Akamai Cloud supports SAML 2.0 single sign-on (generally available since 20 Jul 2026). With this, Keycloak can require a YubiKey for every Linode sign-in.

## 2. Decisions already made (do not reopen)
| Decision | Value | Who, when |
|---|---|---|
| Identity provider | Keycloak | Samuel, 26 Oct 2026 |
| Hosting | A separate small staff Keycloak. Not the customer Keycloak engine. Not on any Linode it guards. Reachable only over Tailscale. | Samuel, 26 Oct 2026 |
| Priority | One of the first Keycloak integrations | Samuel, 26 Oct 2026 |
| Realm | `staff` (one realm, staff only) | plan |
| Factor | YubiKey passkey with PIN and touch. No time-code, SMS or password fallback for normal users. | plan |

SAML sign-in passes through the browser. Linode never calls Keycloak, so Tailscale-only access works. The signing-in browser must be on Tailscale.

## 3. Approval gates (hard rules)
- You may build and test Keycloak (steps A to C) without asking. Nothing at Linode changes.
- Each Linode change needs Samuel's explicit go: creating users, the identity provider configuration, included or excluded users, and `enforce`. Ask once per gate. Say what changes and how to undo it.
- Never set `enforce` to true until an emergency user has been proven to sign in.
- Never put secrets in a repository, ticket or chat. Emergency passwords and time-code seeds stay offline with Samuel.

## 4. Work
### A. Host
1. A small host outside this Linode account, because this Keycloak guards every Linode in it. Not the OpenBao host (`bao-1`). Keycloak 26 or later. Postgres or the default database, with backups.
   - Keep the database password and other boot secrets in a runtime file on the host. Keycloak must start without OpenBao.
2. Listen on Tailscale only. No public DNS record, no Cloudflare tunnel, no public port.
3. TLS with a certificate for the Tailscale host name. Use this host name for the relying party ID. Do not change it later, because the registered keys are bound to it.
4. Manage the realm as code if the platform uses OpenTofu (Keycloak provider). Keep secrets out of state where you can.

### B. Realm `staff`
1. The admin console (master realm) needs WebAuthn for every admin. Remove password-only admins after you test.
2. Turn off user registration and "forgot password".
3. Users: the email must equal the Linode user email exactly. Mark email verified.
4. WebAuthn Passwordless Policy:
   - Signature algorithms: ES256, EdDSA.
   - Attestation conveyance: direct.
   - Authenticator attachment: cross-platform.
   - Require discoverable credential: yes.
   - User verification: required.
   - Acceptable AAGUIDs: YubiKey 5 series only. Get the list from Yubico's published AAGUID list for the models Samuel owns.
5. Each person registers two YubiKeys.
6. Turn on login events and admin events.

### C. Flow and SAML client
1. Flow `linode-browser`: copy "browser". Keep only the username step (optional with discoverable login) and "WebAuthn Passwordless Authenticator" as REQUIRED. Remove the Cookie, Identity Provider Redirector, OTP and conditional steps. With no Cookie step, each Linode sign-in needs a fresh touch.
2. Client: import `https://login.linode.com/saml/sp/metadata`. Check these values:
   - Client ID: `https://login.linode.com/saml/sp`
   - Assertion Consumer Service (POST): `https://login.linode.com/saml/sp/login/acs`
   - Name ID format: email. Force name ID format: on.
   - Sign assertions: on (Akamai requires it). Sign documents: on. RSA_SHA256.
   - Force POST binding: on.
   - Client signature required: match the metadata (off if it has no signing key).
   - Advanced: browser flow override `linode-browser`. Assertion lifespan 5 minutes. Client session idle 15 minutes, max 1 hour (Samuel may change these).
3. Export the realm metadata: `https://<tailscale-host>/realms/staff/protocol/saml/descriptor`.

### D. Linode (each item needs Samuel's go)
Use a short-lived personal access token with account read/write. Delete it after.
1. Emergency users: one or two unrestricted users (for example `breakglass-1`). Cloud Manager login, not Google. Password of 32 or more characters, in two halves. Time-code two-factor. Seed stored offline. Email to a mailbox that only Samuel can open. Samuel holds the secrets. You never see them.
2. Create the identity provider configuration from the Keycloak metadata. Set `enforce` to false. Identity element: Name ID. Add the realm signing certificate. Record the `id`.
3. Included users: Samuel's username only. Samuel signs in from a private window on Tailscale. Expect the Keycloak page and a YubiKey prompt.
4. Excluded users: the emergency usernames. Samuel proves that each one signs in.
5. Enforce: set `enforce` to true.
API guide: https://techdocs.akamai.com/linode-api/reference/configure-sso-login. Concepts: https://techdocs.akamai.com/cloud-computing/docs/single-sign-on-cm

### E. Alerts (Grafana Cloud)
- Linode: read `/account/logins` and `/account/events` every few minutes with a read-only token. Alert on an emergency user sign-in, a sign-in from a new address, `password_reset`, rescue boot, rebuild, `lish_boot`, and user or grant changes.
- Keycloak: alert on a new WebAuthn registration, failed logins, and any admin event.

## 5. Acceptance tests (report each result to Samuel)
1. An enforced user cannot sign in with Google.
2. Sign-in through Keycloak without a YubiKey fails. With the YubiKey (PIN and touch), it works.
3. A second Linode sign-in inside the Keycloak session still asks for a touch.
4. A phone or laptop passkey is refused (AAGUID check).
5. From a device that is not on Tailscale, the Keycloak page does not load.
6. Each emergency user signs in, and an alert fires.
7. Rollback works: `enforce` false from an emergency user.
8. Record how long Cloud Manager stays signed in after one sign-in. This is not documented.

## 6. Not in scope, or not fixed by this work
- Lish SSH gateway: Samuel sets the mode to "keys only" with a hardware SSH key. Single sign-on does not cover it.
- Personal access tokens skip sign-in. Keep them short-lived and narrow. This is a separate task.
- A Cloud Manager session that is already open needs no new touch.
- The customer Keycloak engine is a separate system. Do not share realms, keys or admins with it.

## 7. Risks
- If Keycloak or Tailscale is down, normal users cannot sign in. Use an emergency user.
- Certificate rotation: add the new certificate to the Linode configuration BEFORE Keycloak signs with it. Then remove the old certificate.
- Whoever has Keycloak admin rights can reach root on every Linode. Treat Keycloak admin as root.
- Lost YubiKey: use the spare. Then delete the lost credential in Keycloak.

## 8. Shared dependency with OpenBao
The OpenBao handover (`plans/openbao-handover.md` on branch `claude/project-thread-4x84ga`, and `plans/openbao-deployment.md`) uses this same staff Keycloak for human sign-in. Build them to agree:
- Same Keycloak, realm `staff`. OpenBao adds a confidential OIDC client `openbao` with flow `openbao-browser`, which is a copy of `linode-browser` (no Cookie step, YubiKey AAGUIDs only, user verification required).
- OpenBao adds a groups claim mapper and the groups `bao-admins`, `bao-operators` and `bao-readers`. Do not let these groups change the Linode client.
- Start order: Keycloak must not need OpenBao to start, and OpenBao must not need Keycloak to start or unseal. Keycloak boot secrets stay in its own runtime file.
- Host: Keycloak and OpenBao are on different hosts.
- Later, OpenBao can hold Keycloak's SMTP and Grafana keys through an agent, but never its boot secrets.
- If Keycloak is down, Linode uses the emergency users and OpenBao uses its own break-glass method. Both must be tested.
- If the two handovers differ, ask Samuel before you build.
