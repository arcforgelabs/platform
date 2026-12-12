# Install only in the reviewed, attended canary approval deployment.
variable "runner_canary_approval_client_enabled" {
  type        = bool
  default     = false
  description = "Install the dedicated Staff browser client for the one-box runner canary."
}

resource "keycloak_openid_client" "runner_canary_approval" {
  count       = var.runner_canary_approval_client_enabled ? 1 : 0
  realm_id    = keycloak_realm.staff.id
  client_id   = "openbao-runner-canary"
  name        = "Arc Forge one-box runner canary approval"
  access_type = "CONFIDENTIAL"
  enabled     = true

  standard_flow_enabled                     = true
  implicit_flow_enabled                     = false
  direct_access_grants_enabled              = false
  service_accounts_enabled                  = false
  oauth2_device_authorization_grant_enabled = false
  pkce_code_challenge_method                = "S256"
  valid_redirect_uris = [
    for suffix in ["", "-2", "-3", "-4", "-5"] :
    "https://prod-forge-openbao${suffix}.tail652898.ts.net:8200/v1/auth/oidc-runner-canary/oidc/callback"
  ]
  full_scope_allowed    = false
  access_token_lifespan = "300"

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

resource "keycloak_openid_client_default_scopes" "runner_canary_approval" {
  count          = length(keycloak_openid_client.runner_canary_approval)
  realm_id       = keycloak_realm.staff.id
  client_id      = keycloak_openid_client.runner_canary_approval[count.index].id
  default_scopes = ["basic"]
}

resource "keycloak_openid_client_optional_scopes" "runner_canary_approval" {
  count           = length(keycloak_openid_client.runner_canary_approval)
  realm_id        = keycloak_realm.staff.id
  client_id       = keycloak_openid_client.runner_canary_approval[count.index].id
  optional_scopes = []
}
