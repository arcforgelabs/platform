# Distinguish staff and admin passkeys

Related: [platform#1114](https://github.com/arcforgelabs/platform/issues/1114),
[platform#1142](https://github.com/arcforgelabs/platform/issues/1142).
This records the 13 November 2026 repair and its safety checks, not a new
authorization to access realms or change a key.

## Why the choices looked identical

The staff and master realms share a relying party (RP) ID, and the two
accounts can share a username. Keycloak 26.8.2 sends that username as both
WebAuthn `name` and `displayName` at registration. First and last names do
not supply these fields. A Keycloak credential label is separate from the
user information stored on the authenticator; changing that label does not
repair an ambiguous browser picker.

For this version, the WebAuthn user handle is the UTF-8 Keycloak user ID:
Java Base64url-encodes it for the page and the browser decodes it to bytes.
A matching username or RP alone therefore cannot distinguish the realms.

## Supported operation and limits

Use an existing credential-management implementation that supports updating
user information on the selected authenticator. The completed repair used
the installed `python-fido2` API,
`CredentialManagement.update_user_info(credential_descriptor, user_entity)`.
It kept the credential descriptor and user handle unchanged and changed only
`name` and `displayName`, with distinct STAFF and ADMIN wording. No helper
script or copy-and-paste write command is published here.

The official libfido2 **1.14.0** manual also documents `fido2-token -Sc`
with `-i` (credential ID), `-k` (user ID), `-n` (name) and `-p` (display name).
Its IDs are Base64-encoded blobs. That CLI path was **not** used or validated
in this repair; it is not a verified automated alternative. The linked
python-fido2 **1.1.2** source documents the API contract, not the version of
the installed package used during the repair, which is not recorded here.
Neither source establishes support on every firmware or installed version.

Do not reset the key, delete credentials, re-enrol, rename accounts, or change
the RP ID, realm configuration or authentication policy to fix labels. Stop
on unsupported operations or uncertain identity instead of trying a fallback.
This repair does not change how future registrations are named.

## Operator checkpoints

A repeat operation needs its own approved scope and a private local session.
Keep an unchanged spare available through first-key browser acceptance. Work
on one selected key at a time; the human enters its PIN locally, never in
chat, an agent prompt, command arguments or published logs.

1. Confirm the selected key, installed library/API version and support for
   the user-information update operation. Do not infer update support from
   credential enumeration alone.
2. Privately enumerate the relevant entries. Before any edit, map **both**
   staff and master entries exactly to their realm-specific user identities,
   using authorized identity evidence from the fixed TLS device-sign-in
   endpoints. In the completed repair, each realm token subject was matched
   to the decoded authenticator user handle (the Keycloak user ID). Verify
   the issuer/realm as well as the subject; do not match by username, picker
   position or RP alone. Stop if either mapping is missing or ambiguous.
3. Keep the mapping and original values in private local custody. A Keycloak
   credential record ID is not a substitute for the authenticator credential
   ID. Revoke the temporary in-memory realm tokens before authenticator
   writes, as in the completed repair. No private token-acquisition or
   raw-ID-paste procedure is implied by this checklist.
4. For each mapped entry, preserve its credential descriptor and exact user
   handle; update only `name` and `displayName` through the supported API.
   Stop on any failure. Do not guess, delete, reset or automatically roll back.
5. Read back both entries and compare names, credential IDs and user handles
   with the private mapping: only the intended names may differ. Then use
   the actual browser picker to require visibly distinct choices and
   successful staff and master sign-ins on the first key. A successful API
   return or readback alone does not prove browser acceptance.
6. Only after that acceptance, and within the approved scope, repeat on
   another key with its own mapping and exact readback. Keep another key
   unchanged while each selected key is being edited. Record browser testing
   separately for each key; never infer it from another key or from readback.

Do not publish tokens, PINs, device codes, serials, credential IDs, user
handles, account lists or raw enumeration/debug output. Report only redacted
outcomes; retain private comparisons locally, not in a PR.

## Recorded acceptance — 13 November 2026

The operation report for #1142 records exact realm/handle mapping before
edits and revocation of the in-memory tokens before writes. Only the stored
name fields were changed. On the first key the picker visibly distinguished
the choices, and browser sign-ins to both realms succeeded.

Two backup keys then passed exact readback of names, credential IDs and user
handles (exit 0). Samuel declined additional browser tests on those backups;
their browser acceptance was **not tested**. This documentation change runs
no hardware, private realm, production, mail or restore operation.

## Versioned primary sources

- [Keycloak 26.8.2 registration: username and UTF-8 user ID](https://github.com/keycloak/keycloak/blob/26.8.2/services/src/main/java/org/keycloak/authentication/requiredactions/WebAuthnRegister.java).
- [Keycloak 26.8.2 browser: name, displayName and decoded handle](https://github.com/keycloak/keycloak/blob/26.8.2/themes/src/main/resources/theme/base/login/resources/js/webauthnRegister.js).
- [libfido2 1.14.0: fido2-token manual](https://github.com/Yubico/libfido2/blob/1.14.0/man/fido2-token.1).
- [python-fido2 1.1.2: update_user_info API](https://github.com/Yubico/python-fido2/blob/1.1.2/fido2/ctap2/credman.py).
