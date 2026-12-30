# One release only. Keep off until the private owner and isolated mount are verified.
variable "console_3045_approval_enabled" {
  type    = bool
  default = false
}

resource "keycloak_openid_client" "console_3045" {
  realm_id    = keycloak_realm.staff.id
  client_id   = "openbao-console-3045"
  name        = "Arc Forge Console #3045 - one reviewed plan - Samuel only"
  access_type = "PUBLIC"
  enabled     = var.console_3045_approval_enabled

  standard_flow_enabled                     = false
  implicit_flow_enabled                     = false
  direct_access_grants_enabled              = false
  oauth2_device_authorization_grant_enabled = true
  oauth2_device_code_lifespan               = "300"
  oauth2_device_polling_interval            = "5"
  access_token_lifespan                     = "300"
  consent_required                          = true
  full_scope_allowed                        = false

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

resource "keycloak_openid_client_default_scopes" "console_3045" {
  realm_id       = keycloak_realm.staff.id
  client_id      = keycloak_openid_client.console_3045.id
  default_scopes = ["basic"]
}

resource "keycloak_openid_audience_protocol_mapper" "console_3045" {
  realm_id                 = keycloak_realm.staff.id
  client_id                = keycloak_openid_client.console_3045.id
  name                     = "audience-openbao-console-3045"
  included_custom_audience = "openbao-console-3045"
  add_to_access_token      = true
  add_to_id_token          = false
}

resource "keycloak_openid_hardcoded_claim_protocol_mapper" "console_3045" {
  for_each = {
    console_3045_holder  = keycloak_user.staff["samuel"].id
    console_3045_release = "34e3751e9a19fb3b10ab532ef7129a0297fd7430"
    console_3045_action  = "console-production/artifacts-3045"
  }
  realm_id            = keycloak_realm.staff.id
  client_id           = keycloak_openid_client.console_3045.id
  name                = each.key
  claim_name          = each.key
  claim_value         = each.value
  claim_value_type    = "String"
  add_to_access_token = true
  add_to_id_token     = false
}
