# The master realm is the admin console. Whoever is admin here can reach root
# on every Linode, so admin is treated as root. No person is a master admin
# today: OpenTofu signs in as the bootstrap service account (client
# credentials). If a person is added, the browser flow below gives them a
# YubiKey passkey and nothing else; there is no password admin to remove.
import {
  to = keycloak_realm.master
  id = "master"
}

resource "keycloak_realm" "master" {
  realm        = "master"
  enabled      = true
  display_name = "Keycloak admin (staff)"

  registration_allowed   = false
  reset_password_allowed = false
  remember_me            = false
  ssl_required           = "all"

  sso_session_idle_timeout = "15m"
  sso_session_max_lifespan = "1h"

  web_authn_passwordless_policy {
    relying_party_entity_name         = "Arc Forge staff admin"
    relying_party_id                  = local.passwordless_policy.relying_party_id
    signature_algorithms              = local.passwordless_policy.signature_algorithms
    attestation_conveyance_preference = local.passwordless_policy.attestation_conveyance_preference
    authenticator_attachment          = local.passwordless_policy.authenticator_attachment
    discoverable_credential           = local.passwordless_policy.discoverable_credential
    user_verification_requirement     = local.passwordless_policy.user_verification_requirement
    avoid_same_authenticator_register = local.passwordless_policy.avoid_same_authenticator_register
    acceptable_aaguids                = local.passwordless_policy.acceptable_aaguids
    passwordless_passkeys_enabled     = false
  }

  terraform_deletion_protection = true
}

resource "keycloak_authentication_flow" "admin_browser" {
  realm_id    = keycloak_realm.master.id
  alias       = "admin-browser"
  description = "Admin console: YubiKey passkey only."
}

resource "keycloak_authentication_execution" "admin_passkey" {
  realm_id          = keycloak_realm.master.id
  parent_flow_alias = keycloak_authentication_flow.admin_browser.alias
  authenticator     = "webauthn-authenticator-passwordless"
  requirement       = "REQUIRED"
}

resource "keycloak_authentication_bindings" "master" {
  realm_id     = keycloak_realm.master.id
  browser_flow = keycloak_authentication_flow.admin_browser.alias

  depends_on = [keycloak_authentication_execution.admin_passkey]
}

resource "keycloak_realm_events" "master" {
  realm_id                     = keycloak_realm.master.id
  events_enabled               = true
  events_expiration            = 7776000
  admin_events_enabled         = true
  admin_events_details_enabled = true
  events_listeners             = ["jboss-logging"]
}
