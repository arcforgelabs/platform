# staff-keycloak

Realm `staff` on the staff Keycloak (platform#182), as code: the YubiKey-only
sign-in for Linode Cloud Manager. Runbook: arcforgelabs/security
`runbooks/linode-sso-keycloak.md`. The host is `tofu/staff-keycloak-host`.

```text
Linode login (email) ──redirect──> Keycloak realm staff, flow linode-browser
  └─ YubiKey 5 passkey: PIN + touch, every time (no Cookie step)
Keycloak ──signed SAML assertion (Name ID = email), through the browser──> login.linode.com/saml/sp/login/acs
```

| File | What it holds |
|---|---|
| `realm.tf` | Realm `staff`: no registration, no "forgot password", sessions 15 min idle / 1 h max, login and admin events (90 days, to the journal), required actions (passkey registration on; password, time code, recovery codes off), the `saml-2026` RSA signing key, the people |
| `webauthn.tf` | The WebAuthn Passwordless Policy, flows `linode-browser` and `staff-browser` (one step: WebAuthn Passwordless, REQUIRED) |
| `linode.tf` | SAML client `https://login.linode.com/saml/sp`, from Linode's SP metadata |
| `master.tf` | Master realm (admin console): the same YubiKey policy and a passkey-only browser flow, events. No person is admin |
| `yubikey5-aaguids.json` | Every FIDO-certified YubiKey 5 AAGUID, from the FIDO Alliance Metadata Service |
| `staff.auto.tfvars` | People. Email = Linode user email, exactly |

## Policy

| Setting | Value |
|---|---|
| Relying party ID | `prod-staff-keycloak.tail652898.ts.net` (never change it) |
| Signature algorithms | ES256, Ed25519 (Keycloak's name for EdDSA) |
| Attestation conveyance | direct; the host's trust store holds Yubico's attestation certificates |
| Authenticator attachment | cross-platform |
| Discoverable credential | required |
| User verification | required (PIN) |
| Acceptable AAGUIDs | the 42 YubiKey 5 AAGUIDs |

Proven on Keycloak 26.8.1 (platform#182 PR, Evidence): a key with
attestation `none` is refused when AAGUIDs are set, and a key whose
attestation chain is not Yubico's is refused ("invalid cert path").

## Apply

On the gateway, from a copy of a merged commit, after the host exists:

1. `scripts/staff-keycloak/fetch-admin-client.sh` puts `KEYCLOAK_CLIENT_ID`
   and `KEYCLOAK_CLIENT_SECRET` into `apply/staff-keycloak.env`.
2. `platform-tofu` plan and apply this stack. Then plan again: the first
   apply reads the signing keys before the new key exists, so the
   `saml_signing_certificates` output is complete only after the second run.
3. A Deploy record.

The provider signs in with client credentials, so the passkey-only browser
flows do not lock it out. Class `main`.

## Enrol a person

1. Add them to `staff.auto.tfvars` and apply. The user gets the required
   action "register passkey".
2. `scripts/staff-keycloak/kc_admin.py enrol <username>` sends a 15-minute
   link to their email. They open it in a browser on the tailnet, insert
   YubiKey 1, enter the PIN and touch it.
3. Run it again for YubiKey 2 (the spare). `kc_admin.py keys <username>`
   must list two passkeys.

Mail goes through the Google Workspace SMTP relay, which must accept the
host's Vultr address (Samuel, Workspace admin console, once).

## Rotate the signing key

1. Add a new `keycloak_realm_keystore_rsa_generated` with `active = false`
   and a higher priority. Apply.
2. `linode_sso.py add-cert` with the new certificate (Samuel's go).
3. Set the new key `active = true`. Apply. Prove a Linode sign-in.
4. Remove the old key here, and its certificate at Linode.

## Lost YubiKey

Sign in with the spare. `kc_admin.py keys <username>`, then
`kc_admin.py delete-key <username> <id>`. Enrol a new spare.

## OpenBao (later)

The OpenBao work adds a confidential OIDC client `openbao`, a flow
`openbao-browser` (a copy of `linode-browser`), a groups mapper and the groups
`bao-admins`, `bao-operators`, `bao-readers` in this realm. They must not
change `keycloak_saml_client.linode` or `linode-browser`.
