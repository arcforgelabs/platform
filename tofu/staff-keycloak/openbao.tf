# Staff sign-in to OpenBao (approved 26 Oct 2026; build #220).
# OpenBao never calls Keycloak: its JWT mount auth/jwt-staff pins the public
# half of the openbao-2026 key and the issuer below (no OIDC role, no
# discovery). The CLI helper gets a 5-minute token by device sign-in; the
# person approves with a YubiKey on the passkey-only flow, every time.

# Its own ES256 key, so the OpenBao pin and the Linode certificate rotate
# apart. Only openbao-cli and isolated openbao-mint sign with it (ES256);
# every other client keeps the RS256 saml-2026 key.
resource "keycloak_realm_keystore_ecdsa_generated" "openbao_2026" {
  realm_id           = keycloak_realm.staff.id
  name               = "openbao-2026"
  elliptic_curve_key = "P-256"
  priority           = 100
  active             = true
  enabled            = true
}

# Its own copy of linode-browser, so either can change without the other.
resource "keycloak_authentication_flow" "openbao_browser" {
  realm_id    = keycloak_realm.staff.id
  alias       = "openbao-browser"
  description = "OpenBao staff sign-in: YubiKey passkey with PIN and touch on every sign-in."
}

resource "keycloak_authentication_execution" "openbao_passkey" {
  realm_id          = keycloak_realm.staff.id
  parent_flow_alias = keycloak_authentication_flow.openbao_browser.alias
  authenticator     = "webauthn-authenticator-passwordless"
  requirement       = "REQUIRED"
}

resource "keycloak_openid_client" "openbao_cli" {
  realm_id    = keycloak_realm.staff.id
  client_id   = "openbao-cli"
  name        = "OpenBao staff sign-in (device sign-in, 5 minutes)"
  access_type = "PUBLIC"
  enabled     = true

  standard_flow_enabled                     = false
  implicit_flow_enabled                     = false
  direct_access_grants_enabled              = false
  oauth2_device_authorization_grant_enabled = true
  oauth2_device_code_lifespan               = "300"
  oauth2_device_polling_interval            = "5"
  access_token_lifespan                     = "300"
  consent_required                          = false
  full_scope_allowed                        = false

  # A fresh YubiKey touch for each sign-in, as for Linode.
  authentication_flow_binding_overrides {
    browser_id = keycloak_authentication_flow.openbao_browser.id
  }

  extra_config = {
    "access.token.signed.response.alg" = "ES256"
    "id.token.signed.response.alg"     = "ES256"
  }

  depends_on = [
    keycloak_authentication_execution.openbao_passkey,
    keycloak_realm_keystore_ecdsa_generated.openbao_2026,
  ]
}

# Only the claims OpenBao reads: sub (user_claim, from the basic scope), aud
# (bound_audiences) and groups (policies).
resource "keycloak_openid_client_default_scopes" "openbao_cli" {
  realm_id       = keycloak_realm.staff.id
  client_id      = keycloak_openid_client.openbao_cli.id
  default_scopes = ["basic"]
}

resource "keycloak_openid_audience_protocol_mapper" "openbao_cli" {
  realm_id                 = keycloak_realm.staff.id
  client_id                = keycloak_openid_client.openbao_cli.id
  name                     = "audience-openbao"
  included_custom_audience = "openbao"
  add_to_access_token      = true
  add_to_id_token          = false
}

resource "keycloak_openid_group_membership_protocol_mapper" "openbao_cli" {
  realm_id            = keycloak_realm.staff.id
  client_id           = keycloak_openid_client.openbao_cli.id
  name                = "groups"
  claim_name          = "groups"
  full_path           = false
  add_to_access_token = true
  add_to_id_token     = false
  add_to_userinfo     = false
}

# The public keys OpenBao pins (jwt_validation_pubkeys).
data "keycloak_realm_keys" "staff_es256" {
  realm_id   = keycloak_realm.staff.id
  algorithms = ["ES256"]
  status     = ["ACTIVE", "PASSIVE"]

  depends_on = [keycloak_realm_keystore_ecdsa_generated.openbao_2026]
}

# OpenBao groups (#220): staff-write puts keys and never reads them back;
# staff-approve approves a gateway read of a vendor parent key. The jwt-staff
# role staff maps each to the OpenBao group and policy of the same name.
resource "keycloak_group" "openbao" {
  for_each = var.openbao_groups

  realm_id = keycloak_realm.staff.id
  name     = each.key
}

resource "keycloak_group_memberships" "openbao" {
  for_each = var.openbao_groups

  realm_id = keycloak_realm.staff.id
  group_id = keycloak_group.openbao[each.key].id
  members  = [for username in each.value : keycloak_user.staff[username].username]
}

# #781: isolated mint approval, never a general staff sign-in.
resource "keycloak_openid_client" "openbao_mint" {
  realm_id    = keycloak_realm.staff.id
  client_id   = "openbao-mint"
  name        = "Arc Forge vendor-parent approval (Cloudflare/Linode) - compare job code"
  access_type = "PUBLIC"
  enabled     = true

  standard_flow_enabled                     = false
  implicit_flow_enabled                     = false
  direct_access_grants_enabled              = false
  oauth2_device_authorization_grant_enabled = true
  oauth2_device_code_lifespan               = "300"
  oauth2_device_polling_interval            = "5"
  access_token_lifespan                     = "300"
  consent_required                          = true
  # Request consent, not an every-job guarantee: Keycloak can reuse grants.
  # Activation must prove a displayed scope and same-user repeat sign-in.
  full_scope_allowed = false

  # A fresh YubiKey touch for each sign-in, as for Linode.
  authentication_flow_binding_overrides {
    browser_id = keycloak_authentication_flow.openbao_browser.id
  }

  extra_config = {
    "access.token.signed.response.alg" = "ES256"
    "id.token.signed.response.alg"     = "ES256"
  }

  depends_on = [
    keycloak_authentication_execution.openbao_passkey,
    keycloak_realm_keystore_ecdsa_generated.openbao_2026,
  ]
}

# Only the claims OpenBao reads: sub (user_claim, from the basic scope), aud
# (bound_audiences) and groups (policies).
resource "keycloak_openid_client_default_scopes" "openbao_mint" {
  realm_id       = keycloak_realm.staff.id
  client_id      = keycloak_openid_client.openbao_mint.id
  default_scopes = ["basic"]
}

resource "keycloak_openid_audience_protocol_mapper" "openbao_mint" {
  realm_id                 = keycloak_realm.staff.id
  client_id                = keycloak_openid_client.openbao_mint.id
  name                     = "audience-openbao-mint"
  included_custom_audience = "openbao-mint"
  add_to_access_token      = true
  add_to_id_token          = false
}

resource "keycloak_openid_group_membership_protocol_mapper" "openbao_mint" {
  realm_id            = keycloak_realm.staff.id
  client_id           = keycloak_openid_client.openbao_mint.id
  name                = "groups"
  claim_name          = "groups"
  full_path           = false
  add_to_access_token = true
  add_to_id_token     = false
  add_to_userinfo     = false
}

# One action, one private staff holder. No customer identity or support-deep role.
resource "keycloak_openid_client" "git_repair" {
  realm_id    = keycloak_realm.staff.id
  client_id   = "openbao-git-repair"
  name        = "Arc Forge c235hc fixed Git repair - Samuel only - compare job code"
  access_type = "PUBLIC"
  enabled     = true

  standard_flow_enabled                     = false
  implicit_flow_enabled                     = false
  direct_access_grants_enabled              = false
  oauth2_device_authorization_grant_enabled = true
  oauth2_device_code_lifespan               = "300"
  oauth2_device_polling_interval            = "5"
  access_token_lifespan                     = "300"
  consent_required                          = true
  # Request consent, not an every-job guarantee: Keycloak can reuse grants.
  # Activation must prove a displayed scope and same-user repeat sign-in.
  full_scope_allowed = false

  # A fresh YubiKey touch for each sign-in, as for Linode.
  authentication_flow_binding_overrides {
    browser_id = keycloak_authentication_flow.openbao_browser.id
  }

  extra_config = {
    "access.token.signed.response.alg" = "ES256"
    "id.token.signed.response.alg"     = "ES256"
  }

  depends_on = [
    keycloak_authentication_execution.openbao_passkey,
    keycloak_realm_keystore_ecdsa_generated.openbao_2026,
  ]
}

# Only the claims OpenBao reads: sub (user_claim, from the basic scope), aud
# (bound_audiences) and groups (policies).
resource "keycloak_openid_client_default_scopes" "git_repair" {
  realm_id       = keycloak_realm.staff.id
  client_id      = keycloak_openid_client.git_repair.id
  default_scopes = ["basic"]
}

resource "keycloak_openid_audience_protocol_mapper" "git_repair" {
  realm_id                 = keycloak_realm.staff.id
  client_id                = keycloak_openid_client.git_repair.id
  name                     = "audience-openbao-git-repair"
  included_custom_audience = "openbao-git-repair"
  add_to_access_token      = true
  add_to_id_token          = false
}


resource "keycloak_openid_hardcoded_claim_protocol_mapper" "git_repair" {
  for_each = {
    git_repair_holder = keycloak_user.staff["samuel"].id
    git_repair_action = "c235hc/git-repair"
  }
  realm_id            = keycloak_realm.staff.id
  client_id           = keycloak_openid_client.git_repair.id
  name                = each.key
  claim_name          = each.key
  claim_value         = each.value
  claim_value_type    = "String"
  add_to_access_token = true
  add_to_id_token     = false
  add_to_userinfo     = false
}
