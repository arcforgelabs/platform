# Only this client receives this audience. The Worker compares signed sub to
# the signed holder claim, so a different realm member cannot enter.
variable "clawrouter_staging_enabled" {
  type    = bool
  default = false
}

resource "keycloak_openid_client" "clawrouter_staging" {
  count                                     = var.clawrouter_staging_enabled ? 1 : 0
  realm_id                                  = keycloak_realm.staff.id
  client_id                                 = "clawrouter-staging"
  name                                      = "Arc Forge Claw Router staging"
  access_type                               = "PUBLIC"
  standard_flow_enabled                     = true
  implicit_flow_enabled                     = false
  direct_access_grants_enabled              = false
  service_accounts_enabled                  = false
  oauth2_device_authorization_grant_enabled = false
  full_scope_allowed                        = false
  access_token_lifespan                     = "300"
  pkce_code_challenge_method                = "S256"
  valid_redirect_uris                       = ["https://clawrouter-staging.arcforge.au/dashboard"]
  web_origins                               = ["https://clawrouter-staging.arcforge.au"]
  authentication_flow_binding_overrides {
    browser_id = keycloak_authentication_flow.openbao_browser.id
  }
  extra_config = {
    "access.token.signed.response.alg" = "ES256"
  }
  depends_on = [keycloak_authentication_execution.openbao_passkey, keycloak_realm_keystore_ecdsa_generated.openbao_2026]
}
resource "keycloak_openid_client_default_scopes" "clawrouter_staging" {
  count          = length(keycloak_openid_client.clawrouter_staging)
  realm_id       = keycloak_realm.staff.id
  client_id      = keycloak_openid_client.clawrouter_staging[count.index].id
  default_scopes = ["basic"]
}
resource "keycloak_openid_client_optional_scopes" "clawrouter_staging" {
  count           = length(keycloak_openid_client.clawrouter_staging)
  realm_id        = keycloak_realm.staff.id
  client_id       = keycloak_openid_client.clawrouter_staging[count.index].id
  optional_scopes = []
}
resource "keycloak_openid_audience_protocol_mapper" "clawrouter_staging" {
  count                    = length(keycloak_openid_client.clawrouter_staging)
  realm_id                 = keycloak_realm.staff.id
  client_id                = keycloak_openid_client.clawrouter_staging[count.index].id
  name                     = "clawrouter-staging"
  included_custom_audience = "clawrouter-staging"
  add_to_access_token      = true
  add_to_id_token          = false
}
resource "keycloak_openid_hardcoded_claim_protocol_mapper" "clawrouter_staging" {
  count               = length(keycloak_openid_client.clawrouter_staging)
  realm_id            = keycloak_realm.staff.id
  client_id           = keycloak_openid_client.clawrouter_staging[count.index].id
  name                = "stage_holder"
  claim_name          = "stage_holder"
  claim_value         = keycloak_user.staff["samuel"].id
  claim_value_type    = "String"
  add_to_access_token = true
  add_to_id_token     = false
}
