# The master realm is the admin console. Whoever is admin here can reach root
# on every Linode, so admin is treated as root. The admins in admin.tf sign in
# with a YubiKey passkey and nothing else; there is no password admin. The
# bootstrap service account is deleted after the first apply (admin.tf).
import {
  to = keycloak_realm.master
  id = "master"
}

resource "keycloak_realm" "master" {
  realm        = "master"
  enabled      = true
  display_name = "Keycloak admin (staff)"
  # Arc Forge sign-in emails (platform#575). The theme JAR comes from
  # ansible/roles/staff-keycloak: run it before this apply.
  email_theme = "arcforge"

  registration_allowed   = false
  reset_password_allowed = false
  remember_me            = false
  ssl_required           = "all"

  sso_session_idle_timeout = "15m"
  sso_session_max_lifespan = "1h"

  # Admin enrolment links (kc_admin.py --realm master enrol) are
  # execute-actions emails, so this realm needs mail too.
  smtp_server {
    host              = var.smtp.host
    port              = var.smtp.port
    from              = var.smtp.from
    from_display_name = var.smtp.from_display_name
    starttls          = var.smtp.starttls
  }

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

  # Brute-force detection is off by default. Lockout is temporary only: a
  # permanent lockout would let anyone on the tailnet lock Samuel out.
  security_defenses {
    brute_force_detection {
      permanent_lockout                = false
      max_login_failures               = 5
      wait_increment_seconds           = 60
      quick_login_check_milli_seconds  = 1000
      minimum_quick_login_wait_seconds = 60
      max_failure_wait_seconds         = 900
      failure_reset_time_seconds       = 43200
    }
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
