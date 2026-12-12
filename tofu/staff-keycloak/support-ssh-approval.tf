# The native OpenBao browser client for the support SSH approval mount.
# Keep it out of the live realm until the private route and OpenBao policy
# are both ready for an attended cut.
variable "support_ssh_approval_client_enabled" {
  type        = bool
  default     = false
  description = "Install the dedicated Staff browser client for support SSH change approval."
}

resource "keycloak_openid_client" "support_ssh_approval" {
  count       = var.support_ssh_approval_client_enabled ? 1 : 0
  realm_id    = keycloak_realm.staff.id
  client_id   = "openbao-support-ssh-approval"
  name        = "Arc Forge support SSH change approval"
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
    "https://prod-forge-openbao${suffix}.tail652898.ts.net:8200/v1/auth/oidc-support-ssh/oidc/callback"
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

resource "keycloak_openid_client_default_scopes" "support_ssh_approval" {
  count          = length(keycloak_openid_client.support_ssh_approval)
  realm_id       = keycloak_realm.staff.id
  client_id      = keycloak_openid_client.support_ssh_approval[count.index].id
  default_scopes = ["basic"]
}

resource "keycloak_openid_client_optional_scopes" "support_ssh_approval" {
  count           = length(keycloak_openid_client.support_ssh_approval)
  realm_id        = keycloak_realm.staff.id
  client_id       = keycloak_openid_client.support_ssh_approval[count.index].id
  optional_scopes = []
}
