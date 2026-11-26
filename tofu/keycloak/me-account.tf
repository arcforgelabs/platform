# The person's own account page in the console (Samuel, 16 Nov 2026:
# account details in the console, Keycloak in the background only). The
# console Worker signs the person in to this client with PKCE and calls
# Keycloak's Account REST API with their own token (ui/worker/routes/
# me-account.ts). The token holds only the account roles a person already
# has for the stock account page, so the console can do no more than that
# page: no admin role, and no secret (a public client, PKCE S256 required,
# one exact return address, one exact sign-out return address).
resource "keycloak_openid_client" "me_account" {
  count = var.account_page_hostname == "" ? 0 : 1

  realm_id  = keycloak_realm.arcforge.id
  client_id = "console-account"
  name      = "Platform console: your account"
  enabled   = true

  access_type                  = "PUBLIC"
  standard_flow_enabled        = true
  implicit_flow_enabled        = false
  direct_access_grants_enabled = false
  pkce_code_challenge_method   = "S256"
  full_scope_allowed           = false

  valid_redirect_uris = ["https://${var.account_page_hostname}/api/me/account/done"]
  # Console sign-out (ui/worker/sign-out.ts): Keycloak ends the person's
  # session, then sends the browser back here to end the Access session too.
  valid_post_logout_redirect_uris = ["https://${var.account_page_hostname}/auth/signed-out"]
  web_origins                     = []
}

resource "keycloak_openid_client_default_scopes" "me_account" {
  count = var.account_page_hostname == "" ? 0 : 1

  realm_id  = keycloak_realm.arcforge.id
  client_id = keycloak_openid_client.me_account[0].id
  # roles: puts the account client in the token's audience.
  default_scopes = ["basic", "roles"]
}

resource "keycloak_openid_client_optional_scopes" "me_account" {
  count = var.account_page_hostname == "" ? 0 : 1

  realm_id        = keycloak_realm.arcforge.id
  client_id       = keycloak_openid_client.me_account[0].id
  optional_scopes = []
}

# Read the realm through the management client, not the realm resource, as
# management.tf does. A realm update (for example a timeout) then does not
# defer these reads to apply, so the role ids stay known and the three role
# mappers are not replaced (Deploy #1867 stop, 26 Nov 2026).
data "keycloak_openid_client" "account" {
  realm_id  = keycloak_openid_client.management.realm_id
  client_id = "account"
}

# What the stock account page uses: read the profile, change it, and link
# or unlink a provider. Every person has these by the realm's default roles;
# the scope mapping only lets them into this client's token.
locals {
  me_account_roles = ["view-profile", "manage-account", "manage-account-links"]
}

data "keycloak_role" "account" {
  for_each = toset(local.me_account_roles)

  realm_id  = keycloak_openid_client.management.realm_id
  client_id = data.keycloak_openid_client.account.id
  name      = each.key
}

resource "keycloak_generic_role_mapper" "me_account" {
  for_each = var.account_page_hostname == "" ? toset([]) : toset(local.me_account_roles)

  realm_id  = keycloak_realm.arcforge.id
  client_id = keycloak_openid_client.me_account[0].id
  role_id   = data.keycloak_role.account[each.key].id
}
