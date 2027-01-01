# One release only. Keep off until the private owner and isolated mount are verified.
variable "console_2059_approval_enabled" {
  type     = bool
  default  = false
  nullable = false
}

resource "keycloak_openid_client" "console_2059" {
  count       = var.console_2059_approval_enabled ? 1 : 0
  realm_id    = keycloak_realm.staff.id
  client_id   = "openbao-console-2059"
  name        = "Arc Forge Console #2059 - release 53078342034 - Samuel only"
  access_type = "PUBLIC"
  enabled     = var.console_2059_approval_enabled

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
  service_accounts_enabled                  = false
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

resource "keycloak_openid_client_default_scopes" "console_2059" {
  count          = var.console_2059_approval_enabled ? 1 : 0
  realm_id       = keycloak_realm.staff.id
  client_id      = keycloak_openid_client.console_2059[0].id
  default_scopes = ["basic"]
}

resource "keycloak_openid_audience_protocol_mapper" "console_2059" {
  count                    = var.console_2059_approval_enabled ? 1 : 0
  realm_id                 = keycloak_realm.staff.id
  client_id                = keycloak_openid_client.console_2059[0].id
  name                     = "audience-openbao-console-2059"
  included_custom_audience = "openbao-console-2059"
  add_to_access_token      = true
  add_to_id_token          = false
}

resource "keycloak_openid_hardcoded_claim_protocol_mapper" "console_2059" {
  for_each = var.console_2059_approval_enabled ? {
    console_2059_confirmation = "366fdc890dd13b07335d4af441449896d7999df1647fbb5df06ccd204be22e7e"
    # Expected holder only. The receiver must independently pin and check sub.
    console_2059_holder  = keycloak_user.staff["samuel"].id
    console_2059_run     = "53078342034"
    console_2059_release = "cb9a7e723877c238e6d3acc125f623a875baffc5"
    console_2059_action  = "console-production/artifacts-2059"
  } : {}
  realm_id            = keycloak_realm.staff.id
  client_id           = keycloak_openid_client.console_2059[0].id
  name                = each.key
  claim_name          = each.key
  claim_value         = each.value
  claim_value_type    = "String"
  add_to_access_token = true
  add_to_id_token     = false
}

resource "keycloak_openid_client_optional_scopes" "console_2059" {
  count           = var.console_2059_approval_enabled ? 1 : 0
  realm_id        = keycloak_realm.staff.id
  client_id       = keycloak_openid_client.console_2059[0].id
  optional_scopes = []
}
