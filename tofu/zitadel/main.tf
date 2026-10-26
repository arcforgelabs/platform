# zitadel: one sign-in for Arc Forge customers (platform#170). Zitadel is the
# identity provider. Cloudflare Access uses it as the login method for each
# customer's claw, and the customer portal uses it too, so a person signs in
# once and opens every claw their organisation has.
#
#   person -> Zitadel (passkey, or password plus second factor)
#          -> Cloudflare Access "Arc Forge sign-in" -> <name>.arcforge.space
#          -> customer portal (later, its own public repo)
#
# Accounts start from zero: nobody can register themselves. Arc Forge makes
# each customer's organisation and first admin; that admin invites the rest.

locals {
  issuer       = "https://${var.zitadel_domain}"
  access_back  = "https://${var.team_name}.cloudflareaccess.com/cdn-cgi/access/callback"
  portal_url   = var.portal_hostname == "" ? "" : "https://${var.portal_hostname}"
  landing_page = var.portal_hostname == "" ? "https://arcforge.au/" : "https://${var.portal_hostname}/"
}

# Instance-wide rules. Every customer organisation inherits them unless the
# organisation sets its own (an enterprise customer can force its own login).
resource "zitadel_default_login_policy" "default" {
  user_login                    = true
  allow_register                = false
  allow_external_idp            = true
  allow_domain_discovery        = true
  force_mfa                     = true
  force_mfa_local_only          = false
  passwordless_type             = "PASSWORDLESS_TYPE_ALLOWED"
  hide_password_reset           = false
  ignore_unknown_usernames      = true
  disable_login_with_phone      = true
  default_redirect_uri          = local.landing_page
  second_factors                = ["SECOND_FACTOR_TYPE_OTP", "SECOND_FACTOR_TYPE_U2F"]
  multi_factors                 = ["MULTI_FACTOR_TYPE_U2F_WITH_VERIFICATION"]
  password_check_lifetime       = "240h0m0s"
  external_login_check_lifetime = "240h0m0s"
  mfa_init_skip_lifetime        = "0s"
  second_factor_check_lifetime  = "18h0m0s"
  multi_factor_check_lifetime   = "18h0m0s"
}

resource "zitadel_default_lockout_policy" "default" {
  max_password_attempts = 5
  max_otp_attempts      = 5
}

resource "zitadel_default_password_complexity_policy" "default" {
  min_length    = 12
  has_uppercase = false
  has_lowercase = true
  has_number    = false
  has_symbol    = false
}

# Arc Forge's own organisation owns the project. Customer organisations get a
# grant of it, one per customer file (a later change to tofu/customers).
resource "zitadel_org" "arcforge" {
  name = "Arc Forge"
}

resource "zitadel_project" "claws" {
  name   = "Arc Forge claws"
  org_id = zitadel_org.arcforge.id

  # A person with no role on the project cannot finish a sign-in. Roles go
  # into the tokens so Access and the portal can read them.
  project_role_assertion = true
  project_role_check     = true
  has_project_check      = true
}

locals {
  roles = {
    "claw.admin" = "Claw admin: manages the organisation's claws and people"
    "claw.user"  = "Claw user: opens and uses the organisation's claws"
    "support"    = "Arc Forge support"
  }
}

resource "zitadel_project_role" "role" {
  for_each = local.roles

  org_id       = zitadel_org.arcforge.id
  project_id   = zitadel_project.claws.id
  role_key     = each.key
  display_name = each.value
}

# A flat "groups" claim: every role the person holds, for example
# claw:acme. Each claw's Access policy is then one static rule (groups
# contains claw:<name>), so the console never needs a Cloudflare key
# (platform#172). Zitadel runs an action only for people of the organisation
# that owns it, so tofu/customers adds the same action to each customer
# organisation when it makes them.
resource "zitadel_action" "groups_claim" {
  org_id          = zitadel_org.arcforge.id
  name            = "groupsClaim"
  timeout         = "10s"
  allowed_to_fail = false
  script          = file("${path.module}/actions/groupsClaim.js")
}

resource "zitadel_trigger_actions" "groups_claim" {
  for_each = toset(["TRIGGER_TYPE_PRE_USERINFO_CREATION", "TRIGGER_TYPE_PRE_ACCESS_TOKEN_CREATION"])

  org_id       = zitadel_org.arcforge.id
  flow_type    = "FLOW_TYPE_CUSTOMISE_TOKEN"
  trigger_type = each.key
  action_ids   = [zitadel_action.groups_claim.id]
}

# The app Cloudflare Access signs in through.
resource "zitadel_application_oidc" "cloudflare_access" {
  org_id     = zitadel_org.arcforge.id
  project_id = zitadel_project.claws.id
  name       = "Cloudflare Access"

  app_type          = "OIDC_APP_TYPE_WEB"
  auth_method_type  = "OIDC_AUTH_METHOD_TYPE_BASIC"
  grant_types       = ["OIDC_GRANT_TYPE_AUTHORIZATION_CODE"]
  response_types    = ["OIDC_RESPONSE_TYPE_CODE"]
  redirect_uris     = [local.access_back]
  access_token_type = "OIDC_TOKEN_TYPE_JWT"

  # Email, name and roles in the ID token: Access reads only that token.
  id_token_userinfo_assertion = true
  id_token_role_assertion     = true
  access_token_role_assertion = true
  dev_mode                    = false
}

resource "cloudflare_zero_trust_access_identity_provider" "zitadel" {
  account_id = var.account_id
  name       = "Arc Forge sign-in"
  type       = "oidc"

  config = {
    client_id        = zitadel_application_oidc.cloudflare_access.client_id
    client_secret    = zitadel_application_oidc.cloudflare_access.client_secret
    auth_url         = "${local.issuer}/oauth/v2/authorize"
    token_url        = "${local.issuer}/oauth/v2/token"
    certs_url        = "${local.issuer}/oauth/v2/keys"
    scopes           = ["openid", "email", "profile"]
    email_claim_name = "email"
    claims           = ["groups", "urn:zitadel:iam:org:project:roles", "urn:zitadel:iam:user:resourceowner:id"]
    pkce_enabled     = true
  }
}

# The portal's own app, once the portal has an address. Its client secret goes
# to the portal's Worker as a secret, never into the public portal repo.
resource "zitadel_application_oidc" "portal" {
  count = var.portal_hostname == "" ? 0 : 1

  org_id     = zitadel_org.arcforge.id
  project_id = zitadel_project.claws.id
  name       = "Customer portal"

  app_type                  = "OIDC_APP_TYPE_WEB"
  auth_method_type          = "OIDC_AUTH_METHOD_TYPE_BASIC"
  grant_types               = ["OIDC_GRANT_TYPE_AUTHORIZATION_CODE", "OIDC_GRANT_TYPE_REFRESH_TOKEN"]
  response_types            = ["OIDC_RESPONSE_TYPE_CODE"]
  redirect_uris             = ["${local.portal_url}/auth/callback"]
  post_logout_redirect_uris = ["${local.portal_url}/"]
  access_token_type         = "OIDC_TOKEN_TYPE_JWT"

  id_token_userinfo_assertion = true
  id_token_role_assertion     = true
  access_token_role_assertion = true
  dev_mode                    = false
}
