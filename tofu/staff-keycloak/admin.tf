# Admin sign-in without a standing key (Samuel, 26 Oct 2026: prod-forge-gateway
# must hold nothing that can open this Keycloak). The bootstrap admin client
# is used for the first apply only; scripts/staff-keycloak/lock-down.sh then
# deletes it. Each later change uses a 15-minute token that a master admin
# makes with a YubiKey sign-in (scripts/staff-keycloak/admin-token.py).

data "keycloak_role" "master_admin" {
  realm_id = keycloak_realm.master.id
  name     = "admin"
}

resource "keycloak_required_action" "master_register_passkey" {
  realm_id = keycloak_realm.master.id
  alias    = "webauthn-register-passwordless"
  enabled  = true
}

# Master admins. Admin here is root of the platform: keep this list short.
resource "keycloak_user" "master_admin" {
  for_each = var.master_admins

  realm_id       = keycloak_realm.master.id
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

  depends_on = [keycloak_required_action.master_register_passkey]
}

resource "keycloak_user_roles" "master_admin" {
  for_each = var.master_admins

  realm_id   = keycloak_realm.master.id
  user_id    = keycloak_user.master_admin[each.key].id
  role_ids   = [data.keycloak_role.master_admin.id]
  exhaustive = false
}

# Device sign-in for one OpenTofu or kc_admin.py run. Public client: there is
# no secret to steal. The person approves on the passkey-only admin flow, and
# the token lives 15 minutes.
resource "keycloak_openid_client" "tofu_admin" {
  realm_id    = keycloak_realm.master.id
  client_id   = "tofu-admin"
  name        = "OpenTofu admin (device sign-in, 15 minutes)"
  access_type = "PUBLIC"
  enabled     = true

  standard_flow_enabled                     = false
  implicit_flow_enabled                     = false
  direct_access_grants_enabled              = false
  oauth2_device_authorization_grant_enabled = true
  oauth2_device_code_lifespan               = "300"
  oauth2_device_polling_interval            = "5"
  access_token_lifespan                     = "900"
  consent_required                          = false

  authentication_flow_binding_overrides {
    browser_id = keycloak_authentication_flow.admin_browser.id
  }

  depends_on = [keycloak_authentication_execution.admin_passkey]
}

# Keycloak 26.8.2 checks the Admin REST API audience: a token without the
# built-in kc-admin-api scope gets HTTP 401. The upgrade adds it only to
# admin-cli and security-admin-console (upgrading guide, "Admin REST API now
# enforces an audience check"). The other entries are the realm's defaults
# for a new client, kept so the token still carries the admin roles.
resource "keycloak_openid_client_default_scopes" "tofu_admin" {
  realm_id       = keycloak_realm.master.id
  client_id      = keycloak_openid_client.tofu_admin.id
  default_scopes = ["acr", "basic", "email", "profile", "roles", "web-origins", "kc-admin-api"]
}
