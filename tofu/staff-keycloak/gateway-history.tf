# A separate client for the named human's one gateway role action. The staff
# browser flow requires a hardware passkey. Activation is a separate cut.
variable "gateway_history_approval_enabled" {
  type        = bool
  default     = false
  description = "Enable staff device approval for the fixed prod-forge-gateway history reset action."
}

resource "keycloak_openid_client" "gateway_history" {
  count       = var.gateway_history_approval_enabled ? 1 : 0
  realm_id    = keycloak_realm.staff.id
  client_id   = "openbao-gateway-history"
  name        = "Arc Forge production history reset - Samuel only"
  access_type = "PUBLIC"
  enabled     = true

  service_accounts_enabled                  = false
  valid_redirect_uris                       = []
  valid_post_logout_redirect_uris           = []
  web_origins                               = []
  standard_flow_enabled                     = false
  implicit_flow_enabled                     = false
  direct_access_grants_enabled              = false
  oauth2_device_authorization_grant_enabled = true
  oauth2_device_code_lifespan               = "300"
  oauth2_device_polling_interval            = "5"
  access_token_lifespan                     = "300"
  use_refresh_tokens                        = false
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

resource "keycloak_openid_client_default_scopes" "gateway_history" {
  count          = var.gateway_history_approval_enabled ? 1 : 0
  realm_id       = keycloak_realm.staff.id
  client_id      = keycloak_openid_client.gateway_history[0].id
  default_scopes = ["basic"]
}

resource "keycloak_openid_client_optional_scopes" "gateway_history" {
  count           = var.gateway_history_approval_enabled ? 1 : 0
  realm_id        = keycloak_realm.staff.id
  client_id       = keycloak_openid_client.gateway_history[0].id
  optional_scopes = []
}

resource "keycloak_openid_audience_protocol_mapper" "gateway_history" {
  count                    = var.gateway_history_approval_enabled ? 1 : 0
  realm_id                 = keycloak_realm.staff.id
  client_id                = keycloak_openid_client.gateway_history[0].id
  name                     = "audience-openbao-gateway-history"
  included_custom_audience = "openbao-gateway-history"
  add_to_access_token      = true
  add_to_id_token          = false
}

resource "keycloak_openid_hardcoded_claim_protocol_mapper" "gateway_history" {
  for_each = var.gateway_history_approval_enabled ? {
    gateway_history_holder = keycloak_user.staff["samuel"].id
    gateway_history_action = "prod-forge-gateway/history-reset-once"
  } : {}
  realm_id            = keycloak_realm.staff.id
  client_id           = keycloak_openid_client.gateway_history[0].id
  name                = each.key
  claim_name          = each.key
  claim_value         = each.value
  claim_value_type    = "String"
  add_to_access_token = true
  add_to_id_token     = false
}
