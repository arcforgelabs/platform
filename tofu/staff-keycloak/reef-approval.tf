# The native OpenBao browser client for Reef's one-purpose approval mount.
# Keep it out of the live realm until the private route and OpenBao policy
# are both ready for an attended cut.
variable "reef_approval_client_enabled" {
  type        = bool
  default     = false
  description = "Install the dedicated Staff browser client for Reef support SSH approval."
}

resource "keycloak_openid_client" "reef_approval" {
  count       = var.reef_approval_client_enabled ? 1 : 0
  realm_id    = keycloak_realm.staff.id
  client_id   = "openbao-reef-approval"
  name        = "Arc Forge Reef support SSH approval"
  access_type = "CONFIDENTIAL"
  enabled     = true

  standard_flow_enabled                     = true
  implicit_flow_enabled                     = false
  direct_access_grants_enabled              = false
  service_accounts_enabled                  = false
  oauth2_device_authorization_grant_enabled = false
  pkce_code_challenge_method                = "S256"
  valid_redirect_uris                       = ["http://localhost:8250/oidc/callback"]
  full_scope_allowed                        = false
  access_token_lifespan                     = "300"

  authentication_flow_binding_overrides {
    browser_id = keycloak_authentication_flow.openbao_browser.id
  }

  extra_config = {
    "id.token.signed.response.alg" = "ES256"
  }

  depends_on = [
    keycloak_authentication_execution.openbao_passkey,
    keycloak_realm_keystore_ecdsa_generated.openbao_2026,
  ]
}

resource "keycloak_openid_client_default_scopes" "reef_approval" {
  count          = length(keycloak_openid_client.reef_approval)
  realm_id       = keycloak_realm.staff.id
  client_id      = keycloak_openid_client.reef_approval[count.index].id
  default_scopes = ["basic"]
}

resource "keycloak_openid_client_optional_scopes" "reef_approval" {
  count           = length(keycloak_openid_client.reef_approval)
  realm_id        = keycloak_realm.staff.id
  client_id       = keycloak_openid_client.reef_approval[count.index].id
  optional_scopes = []
}
