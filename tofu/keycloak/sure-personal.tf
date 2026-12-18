resource "keycloak_openid_client" "sure_personal" {
  realm_id  = keycloak_realm.arcforge.id
  client_id = "sure-personal"
  name      = "Sure personal finance"
  enabled   = true

  access_type                  = "CONFIDENTIAL"
  standard_flow_enabled        = true
  implicit_flow_enabled        = false
  direct_access_grants_enabled = false
  service_accounts_enabled     = false
  pkce_code_challenge_method   = "S256"
  full_scope_allowed           = false

  valid_redirect_uris = ["https://personal-money.arcforge.au/auth/openid_connect/callback"]
}

resource "keycloak_openid_client_optional_scopes" "sure_personal" {
  realm_id        = keycloak_realm.arcforge.id
  client_id       = keycloak_openid_client.sure_personal.id
  optional_scopes = []
}

resource "keycloak_openid_client_default_scopes" "sure_personal" {
  realm_id       = keycloak_realm.arcforge.id
  client_id      = keycloak_openid_client.sure_personal.id
  default_scopes = ["basic", "profile", "email"]
  depends_on     = [keycloak_openid_client_optional_scopes.sure_personal]
}

output "sure_personal_activation" {
  sensitive = true
  value = try(data.keycloak_user.sure_owner[0].enabled &&
    data.keycloak_user.sure_owner[0].email_verified &&
    data.keycloak_user.sure_owner[0].email == var.sure_owner_email, false) ? {
    client_secret = keycloak_openid_client.sure_personal.client_secret
    owner_subject = data.keycloak_user.sure_owner[0].id
    owner_email   = var.sure_owner_email
  } : null
}
