# Eligibility to request one attended session. This role never grants a shell.
# Keep separate from the gateway role and the Reef change approval client.
variable "support_deep_identity_enabled" {
  type        = bool
  default     = false
  nullable    = false
  description = "Stage the single-host Staff support identity after release review."
}

variable "support_request_client_enabled" {
  type        = bool
  default     = false
  nullable    = false
  description = "Stage one Staff request audience independent of customer provisioning."
}

locals {
  support_deep = toset(concat(
    var.support_deep_identity_enabled ? ["brtnrg"] : [],
    var.support_request_client_enabled ? ["request"] : [],
  ))
}

resource "keycloak_openid_client" "support_deep" {
  for_each                                  = local.support_deep
  realm_id                                  = keycloak_realm.staff.id
  client_id                                 = "staff-support-deep-${each.key}"
  name                                      = "Arc Forge attended admin request - ${each.key}"
  access_type                               = "PUBLIC"
  enabled                                   = true
  standard_flow_enabled                     = false
  implicit_flow_enabled                     = false
  direct_access_grants_enabled              = false
  service_accounts_enabled                  = false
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
  lifecycle {
    precondition {
      condition     = length(local.support_deep) == 1
      error_message = "Do not combine the pilot and shared Staff request clients."
    }
  }
  depends_on = [
    keycloak_authentication_execution.openbao_passkey,
    keycloak_realm_keystore_ecdsa_generated.openbao_2026,
  ]
}

resource "keycloak_role" "support_deep" {
  for_each    = keycloak_openid_client.support_deep
  realm_id    = keycloak_realm.staff.id
  client_id   = each.value.id
  name        = "support-deep"
  description = each.key == "request" ? "Request eligibility only. No box authority." : "Eligible to request attended support on ${each.key} only."
}

# Add just this client role. Never replace the operator's other assignments.
resource "keycloak_user_roles" "support_deep" {
  for_each   = keycloak_role.support_deep
  realm_id   = keycloak_realm.staff.id
  user_id    = keycloak_user.staff["samuel"].id
  role_ids   = [each.value.id]
  exhaustive = false
}

resource "keycloak_openid_client_default_scopes" "support_deep" {
  for_each       = keycloak_openid_client.support_deep
  realm_id       = keycloak_realm.staff.id
  client_id      = each.value.id
  default_scopes = ["basic"]
}

resource "keycloak_openid_client_optional_scopes" "support_deep" {
  for_each        = keycloak_openid_client.support_deep
  realm_id        = keycloak_realm.staff.id
  client_id       = each.value.id
  optional_scopes = []
}

resource "keycloak_generic_role_mapper" "support_deep" {
  for_each  = keycloak_openid_client.support_deep
  realm_id  = keycloak_realm.staff.id
  client_id = each.value.id
  role_id   = keycloak_role.support_deep[each.key].id
}

resource "keycloak_openid_user_client_role_protocol_mapper" "support_deep" {
  for_each                    = keycloak_openid_client.support_deep
  realm_id                    = keycloak_realm.staff.id
  client_id                   = each.value.id
  client_id_for_role_mappings = each.value.client_id
  name                        = "support-roles"
  claim_name                  = "support_roles"
  claim_value_type            = "String"
  multivalued                 = true
  add_to_access_token         = true
  add_to_id_token             = false
  add_to_userinfo             = false
}

resource "keycloak_openid_audience_protocol_mapper" "support_deep" {
  for_each                 = keycloak_openid_client.support_deep
  realm_id                 = keycloak_realm.staff.id
  client_id                = each.value.id
  name                     = "support-audience"
  included_custom_audience = each.value.client_id
  add_to_access_token      = true
  add_to_id_token          = false
}
