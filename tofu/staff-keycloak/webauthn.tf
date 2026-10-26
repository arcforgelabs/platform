# The one WebAuthn policy, used by realm staff and by the master realm (the
# admin console). YubiKey 5 series only, PIN and touch every time.
locals {
  # Every FIDO-certified YubiKey 5 AAGUID (yubikey5-aaguids.json says where
  # the list came from). Narrow it to the models in hand when they are known.
  yubikey5_aaguids = keys(jsondecode(file("${path.module}/yubikey5-aaguids.json")).aaguids)

  passwordless_policy = {
    relying_party_entity_name = "Arc Forge staff"
    relying_party_id          = var.fqdn
    # Keycloak's name for EdDSA is Ed25519.
    signature_algorithms              = ["ES256", "Ed25519"]
    attestation_conveyance_preference = "direct"
    authenticator_attachment          = "cross-platform"
    discoverable_credential           = "required"
    user_verification_requirement     = "required"
    avoid_same_authenticator_register = true
    acceptable_aaguids                = local.yubikey5_aaguids
  }
}

# A browser flow with one step: a discoverable YubiKey passkey, REQUIRED. No
# Cookie step, so an open Keycloak session never skips the touch. No username
# form (the key names the user), no Identity Provider Redirector, no OTP, no
# password and no conditional branch.
resource "keycloak_authentication_flow" "linode_browser" {
  realm_id    = keycloak_realm.staff.id
  alias       = "linode-browser"
  description = "Linode Cloud Manager: YubiKey passkey with PIN and touch on every sign-in."
}

resource "keycloak_authentication_execution" "linode_passkey" {
  realm_id          = keycloak_realm.staff.id
  parent_flow_alias = keycloak_authentication_flow.linode_browser.alias
  authenticator     = "webauthn-authenticator-passwordless"
  requirement       = "REQUIRED"
}

# The realm's own browser flow (account console) is the same one step.
resource "keycloak_authentication_flow" "staff_browser" {
  realm_id    = keycloak_realm.staff.id
  alias       = "staff-browser"
  description = "Realm staff default: YubiKey passkey only."
}

resource "keycloak_authentication_execution" "staff_passkey" {
  realm_id          = keycloak_realm.staff.id
  parent_flow_alias = keycloak_authentication_flow.staff_browser.alias
  authenticator     = "webauthn-authenticator-passwordless"
  requirement       = "REQUIRED"
}

resource "keycloak_authentication_bindings" "staff" {
  realm_id     = keycloak_realm.staff.id
  browser_flow = keycloak_authentication_flow.staff_browser.alias

  depends_on = [keycloak_authentication_execution.staff_passkey]
}
