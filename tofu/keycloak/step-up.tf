# The Citadel staff step-up (ui/worker/staff.ts, tofu/console/step-up.tf).
# A staff big action (make an account, build a box, remove a person, waive
# money) goes to the console path /api/staff/high, whose Access app signs in
# through "Arc Forge step-up". That login method uses its own client, and
# the client's browser flow has no cookie step: Keycloak asks for the
# password and a security key every time, even inside a live session. The
# key step names itself "hwk" in amr, and the Worker checks it.
#
# Cloudflare's generic OpenID Connect login method has no prompt=login
# setting (provider 5: prompt is for Azure AD only), so the flow, not the
# request, makes the sign-in fresh.

resource "keycloak_authentication_flow" "step_up" {
  realm_id    = keycloak_realm.arcforge.id
  alias       = "arcforge staff step-up"
  description = "Password, then a security key, every time. No remembered session."
}

resource "keycloak_authentication_execution" "step_up_password" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_flow.step_up.alias
  authenticator     = "auth-username-password-form"
  requirement       = "REQUIRED"
  priority          = 10
}

# The key step runs only for a person who already has a security key. A
# REQUIRED key step for a person with none would make Keycloak ask them to
# register one there and then, so a password alone could make a new key and
# pass. With no key the flow ends at the password, amr has no "hwk", and the
# Worker refuses the big action (index.ts). A key is set up only through the
# person's normal account page, under their normal sign-in rule.
resource "keycloak_authentication_subflow" "step_up_key" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_flow.step_up.alias
  alias             = "arcforge staff step-up key"
  requirement       = "CONDITIONAL"
  priority          = 20

  depends_on = [keycloak_authentication_execution.step_up_password]
}

resource "keycloak_authentication_execution" "step_up_key_condition" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.step_up_key.alias
  authenticator     = "conditional-user-configured"
  requirement       = "REQUIRED"
  priority          = 10
}

resource "keycloak_authentication_execution" "step_up_key" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.step_up_key.alias
  authenticator     = "webauthn-authenticator"
  requirement       = "REQUIRED"
  priority          = 20

  depends_on = [keycloak_authentication_execution.step_up_key_condition]
}

resource "keycloak_authentication_execution_config" "step_up_amr" {
  for_each = {
    password = { id = keycloak_authentication_execution.step_up_password.id, ref = "pwd" }
    key      = { id = keycloak_authentication_execution.step_up_key.id, ref = "hwk" }
  }

  realm_id     = keycloak_realm.arcforge.id
  execution_id = each.value.id
  alias        = "arcforge-step-up-amr-${each.key}"
  config = {
    "default.reference.value" = each.value.ref
    # The step-up session lasts 15 minutes (tofu/console/step-up.tf).
    "default.reference.maxAge" = "900"
  }
}

resource "keycloak_openid_client" "cloudflare_access_step_up" {
  realm_id  = keycloak_realm.arcforge.id
  client_id = "cloudflare-access-step-up"
  name      = "Cloudflare Access staff step-up"
  enabled   = true

  access_type                  = "CONFIDENTIAL"
  standard_flow_enabled        = true
  implicit_flow_enabled        = false
  direct_access_grants_enabled = false
  service_accounts_enabled     = false
  pkce_code_challenge_method   = "S256"
  full_scope_allowed           = false

  valid_redirect_uris = [local.access_back]

  authentication_flow_binding_overrides {
    browser_id = keycloak_authentication_flow.step_up.id
  }
}

resource "keycloak_openid_client_optional_scopes" "cloudflare_access_step_up" {
  realm_id        = keycloak_realm.arcforge.id
  client_id       = keycloak_openid_client.cloudflare_access_step_up.id
  optional_scopes = []
}

resource "keycloak_openid_client_default_scopes" "cloudflare_access_step_up" {
  realm_id       = keycloak_realm.arcforge.id
  client_id      = keycloak_openid_client.cloudflare_access_step_up.id
  default_scopes = local.default_scopes

  depends_on = [keycloak_openid_client_optional_scopes.cloudflare_access_step_up]
}

resource "keycloak_openid_user_property_protocol_mapper" "step_up_uid" {
  realm_id            = keycloak_realm.arcforge.id
  client_id           = keycloak_openid_client.cloudflare_access_step_up.id
  name                = "uid"
  user_property       = "id"
  claim_name          = "uid"
  claim_value_type    = "String"
  add_to_id_token     = true
  add_to_access_token = true
  add_to_userinfo     = true
}

resource "keycloak_generic_protocol_mapper" "step_up_amr" {
  realm_id        = keycloak_realm.arcforge.id
  client_id       = keycloak_openid_client.cloudflare_access_step_up.id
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

# The stock basic scope omits auth_time from UserInfo. Access must receive
# the real login time, not the time that it issues a new application token.
# Limit this mapper to the staff client; keep the shared basic scope intact.
resource "keycloak_generic_protocol_mapper" "step_up_auth_time" {
  realm_id        = keycloak_realm.arcforge.id
  client_id       = keycloak_openid_client.cloudflare_access_step_up.id
  name            = "staff step-up auth time"
  protocol        = "openid-connect"
  protocol_mapper = "oidc-usersessionmodel-note-mapper"
  config = {
    "user.session.note" = "AUTH_TIME"
    "claim.name"        = "keycloak_auth_time"
    # Access read neither auth_time nor a userinfo-only keycloak_auth_time
    # on the live step-up (Deploy #1701, 24 November 2026), while amr, which
    # is in the ID token as a string list, arrived. So this claim is also in
    # the ID token, as a string; the Worker reads it with Number().
    "jsonType.label"            = "String"
    "id.token.claim"            = "true"
    "access.token.claim"        = "true"
    "userinfo.token.claim"      = "true"
    "introspection.token.claim" = "false"
  }
}

resource "cloudflare_zero_trust_access_identity_provider" "arcforge_step_up" {
  account_id = var.account_id
  name       = "Arc Forge step-up"
  type       = "oidc"

  config = {
    client_id        = keycloak_openid_client.cloudflare_access_step_up.client_id
    client_secret    = keycloak_openid_client.cloudflare_access_step_up.client_secret
    auth_url         = "${local.issuer}/protocol/openid-connect/auth"
    token_url        = "${local.issuer}/protocol/openid-connect/token"
    certs_url        = "${local.issuer}/protocol/openid-connect/certs"
    scopes           = ["openid", "email", "profile", "organization:*"]
    email_claim_name = "email"
    claims           = ["organization", "uid", "amr", "keycloak_auth_time"]
    pkce_enabled     = true
  }
}
