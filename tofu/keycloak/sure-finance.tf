resource "keycloak_openid_client" "sure_finance" {
  realm_id  = keycloak_realm.arcforge.id
  client_id = "sure-finance"
  name      = "Sure personal finance"
  enabled   = true

  access_type                  = "CONFIDENTIAL"
  standard_flow_enabled        = true
  implicit_flow_enabled        = false
  direct_access_grants_enabled = false
  service_accounts_enabled     = false
  pkce_code_challenge_method   = "S256"
  full_scope_allowed           = false

  valid_redirect_uris = ["https://money.arcforge.au/auth/openid_connect/callback"]
}

resource "keycloak_openid_client_optional_scopes" "sure_finance" {
  realm_id        = keycloak_realm.arcforge.id
  client_id       = keycloak_openid_client.sure_finance.id
  optional_scopes = []
}

resource "keycloak_openid_client_default_scopes" "sure_finance" {
  realm_id       = keycloak_realm.arcforge.id
  client_id      = keycloak_openid_client.sure_finance.id
  default_scopes = ["basic", "profile", "email"]
  depends_on     = [keycloak_openid_client_optional_scopes.sure_finance]
}
variable "sure_owner_email" {
  type        = string
  default     = null
  description = "Private gateway input to resolve the Sure owner's subject when preparing activation."

  validation {
    condition     = var.sure_owner_email == null || can(regex("^[a-z0-9][a-z0-9._+-]*@[a-z0-9-]+([.][a-z0-9-]+)+$", var.sure_owner_email))
    error_message = "Give the single approved Arc Forge account email."
  }
}

data "keycloak_user" "sure_owner" {
  count    = var.sure_owner_email == null ? 0 : 1
  realm_id = keycloak_realm.arcforge.id
  username = var.sure_owner_email
}


output "sure_finance_activation" {
  sensitive = true
  value = try(data.keycloak_user.sure_owner[0].enabled &&
    data.keycloak_user.sure_owner[0].email_verified &&
    data.keycloak_user.sure_owner[0].email == var.sure_owner_email, false) ? {
    client_secret = keycloak_openid_client.sure_finance.client_secret
    owner_subject = data.keycloak_user.sure_owner[0].id
    owner_email   = var.sure_owner_email
  } : null
}
