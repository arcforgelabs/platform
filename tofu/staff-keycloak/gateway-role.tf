# A separate client for the named human's one gateway role action. The staff
# browser flow requires a hardware passkey. Activation is a separate cut.
variable "gateway_role_approval_enabled" {
  type        = bool
  default     = false
  description = "Enable staff device approval for the fixed prod-forge-gateway full-role action."
}

resource "keycloak_openid_client" "gateway_role" {
  realm_id    = keycloak_realm.staff.id
  client_id   = "openbao-gateway-role"
  name        = "Arc Forge production gateway full role - Samuel only"
  access_type = "PUBLIC"
  enabled     = var.gateway_role_approval_enabled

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

resource "keycloak_openid_client_default_scopes" "gateway_role" {
  realm_id       = keycloak_realm.staff.id
  client_id      = keycloak_openid_client.gateway_role.id
  default_scopes = ["basic"]
}

resource "keycloak_openid_audience_protocol_mapper" "gateway_role" {
  realm_id                 = keycloak_realm.staff.id
  client_id                = keycloak_openid_client.gateway_role.id
  name                     = "audience-openbao-gateway-role"
  included_custom_audience = "openbao-gateway-role"
  add_to_access_token      = true
  add_to_id_token          = false
}

resource "keycloak_openid_hardcoded_claim_protocol_mapper" "gateway_role" {
  for_each = {
    gateway_role_holder = keycloak_user.staff["samuel"].id
    gateway_role_action = "prod-forge-gateway/role-run"
  }
  realm_id            = keycloak_realm.staff.id
  client_id           = keycloak_openid_client.gateway_role.id
  name                = each.key
  claim_name          = each.key
  claim_value         = each.value
  claim_value_type    = "String"
  add_to_access_token = true
  add_to_id_token     = false
}
