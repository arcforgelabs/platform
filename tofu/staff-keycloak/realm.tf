# Realm staff: staff only, never customers (the customer Keycloak is a
# separate system, platform#170). No self registration, no "forgot password":
# recovery is the spare YubiKey, or the Linode emergency users.
resource "keycloak_realm" "staff" {
  realm        = "staff"
  enabled      = true
  display_name = "Arc Forge staff"
  # Arc Forge sign-in emails (platform#575). The theme JAR comes from
  # ansible/roles/staff-keycloak: run it before this apply.
  email_theme = "arcforge"

  registration_allowed     = false
  reset_password_allowed   = false
  remember_me              = false
  verify_email             = false
  login_with_email_allowed = true
  duplicate_emails_allowed = false
  edit_username_allowed    = false
  ssl_required             = "all"

  # A Keycloak session lasts at most an hour. The Linode flow has no Cookie
  # step, so it asks for a touch even inside a session.
  sso_session_idle_timeout = "15m"
  sso_session_max_lifespan = "1h"
  # Enrolment links (execute-actions email) last 15 minutes.
  action_token_generated_by_admin_lifespan = "15m"

  smtp_server {
    host              = var.smtp.host
    port              = var.smtp.port
    from              = var.smtp.from
    from_display_name = var.smtp.from_display_name
    starttls          = var.smtp.starttls
  }

  web_authn_passwordless_policy {
    relying_party_entity_name         = local.passwordless_policy.relying_party_entity_name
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

# Login and admin events, kept 90 days. jboss-logging writes them to the
# journal, where Alloy ships them to Grafana Cloud (platform#155).
resource "keycloak_realm_events" "staff" {
  realm_id                     = keycloak_realm.staff.id
  events_enabled               = true
  events_expiration            = 7776000
  admin_events_enabled         = true
  admin_events_details_enabled = true
  events_listeners             = ["jboss-logging"]
}

# Passkey registration is the only way in. Password, time-code and recovery
# code setup are off: no fallback factor.
resource "keycloak_required_action" "register_passkey" {
  realm_id = keycloak_realm.staff.id
  alias    = "webauthn-register-passwordless"
  enabled  = true
}

resource "keycloak_required_action" "off" {
  for_each = toset(["UPDATE_PASSWORD", "CONFIGURE_TOTP", "CONFIGURE_RECOVERY_AUTHN_CODES", "webauthn-register", "delete_credential"])

  realm_id = keycloak_realm.staff.id
  alias    = each.key
  enabled  = false
}

# The SAML signing key. Keycloak makes it and keeps the private key; only its
# certificate leaves (to Linode). Rotation: README.md, Rotate the signing key.
resource "keycloak_realm_keystore_rsa_generated" "saml_2026" {
  realm_id  = keycloak_realm.staff.id
  name      = "saml-2026"
  algorithm = "RS256"
  key_size  = 4096
  priority  = 200
  active    = true
  enabled   = true
}

# People. The email is the Linode user's email, and the Name ID Linode reads.
# A new person gets the passkey registration as a required action; an agent
# then sends the 15-minute enrolment link (scripts/staff-keycloak/kc_admin.py enrol).
resource "keycloak_user" "staff" {
  for_each = var.staff

  realm_id       = keycloak_realm.staff.id
  username       = each.key
  email          = each.value.email
  email_verified = true
  first_name     = each.value.first_name
  last_name      = each.value.last_name
  enabled        = true

  lifecycle {
    # Keycloak clears the required action once the key is registered.
    ignore_changes = [required_actions]
  }
  required_actions = ["webauthn-register-passwordless"]
}
