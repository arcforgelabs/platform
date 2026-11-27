# The console's own sign-in (platform#1927, Samuel 27 Nov 2026, option C).
# The console Worker signs a person in at Keycloak itself, with no
# Cloudflare Access app in front of the customer paths, so a person with no
# box takes no Zero Trust seat. Access stays on the boxes, WARP and the
# staff paths (/api/staff/*).
#
# A public client: PKCE S256 required, no secret, one exact return address.
# The Worker (ui/worker/signin.ts) checks the ID token (issuer, audience,
# RS256, azp, nonce), seals the session in a host-only cookie, and refreshes
# at Keycloak every 5 minutes, so a removed or disabled person loses the
# console within minutes. Sign-out stays on the console-account client
# (me-account.tf): its logout ends the whole Keycloak session.
resource "keycloak_openid_client" "console_signin" {
  count = var.account_page_hostname == "" ? 0 : 1

  realm_id  = keycloak_realm.arcforge.id
  client_id = "console-signin"
  name      = "Platform console: sign-in"
  enabled   = true

  access_type                  = "PUBLIC"
  standard_flow_enabled        = true
  implicit_flow_enabled        = false
  direct_access_grants_enabled = false
  pkce_code_challenge_method   = "S256"
  full_scope_allowed           = false

  valid_redirect_uris             = ["https://${var.account_page_hostname}/auth/callback"]
  valid_post_logout_redirect_uris = []
  web_origins                     = []
}

resource "keycloak_openid_client_optional_scopes" "console_signin" {
  count = var.account_page_hostname == "" ? 0 : 1

  realm_id        = keycloak_realm.arcforge.id
  client_id       = keycloak_openid_client.console_signin[0].id
  optional_scopes = []
}

resource "keycloak_openid_client_default_scopes" "console_signin" {
  count = var.account_page_hostname == "" ? 0 : 1

  realm_id  = keycloak_realm.arcforge.id
  client_id = keycloak_openid_client.console_signin[0].id
  # basic: sub (the Keycloak user ID) and auth_time in the ID token.
  # organization: the Worker asks for organization:*, as Access does
  # (main.tf), so every account of the person is in one claim. No groups.
  default_scopes = ["basic", "profile", "email", "organization"]

  depends_on = [keycloak_openid_client_optional_scopes.console_signin]
}

# The sign-in methods, so the console sees a second step or a security key
# as Access did (signin-rules.tf). The same config as the Access mapper.
resource "keycloak_generic_protocol_mapper" "console_signin_amr" {
  count = var.account_page_hostname == "" ? 0 : 1

  realm_id        = keycloak_realm.arcforge.id
  client_id       = keycloak_openid_client.console_signin[0].id
  name            = "amr"
  protocol        = "openid-connect"
  protocol_mapper = "oidc-amr-mapper"
  config = {
    "id.token.claim"            = "true"
    "access.token.claim"        = "true"
    "userinfo.token.claim"      = "true"
    "introspection.token.claim" = "true"
  }
}
