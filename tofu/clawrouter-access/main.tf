# clawrouter-access: the Cloudflare Access locks in front of ClawRouter, the
# one shared model router (plan: thread "Secure ClawRouter behind YubiKey";
# read-only check of the live rules: platform#1173).
#
#   people door  /dashboard, /v1/session, /v1/playground, /v1/oauth/callback
#                -> Arc Forge sign-in, router admin group, security key (amr)
#   admin door   /v1/admin
#                -> the gateway's service token (order runner, meter, #1167)
#                -> or the same people rule (the dashboard calls it in the browser)
#   model door   every other /v1 path: no Access app. The router checks the
#                box's own router key, policy and budget on each call.
#
# Stock upstream only: these are the paths upstream ClawRouter puts behind
# Access; request paths use the router key. The router itself also checks the
# Access session and its admin token.
#
# Samuel, 13 November 2026: all staff use a second step; the factor for each
# access level is a policy. The router admin level needs a hardware security
# key. The group and the factor claim come from tofu/keycloak (access levels,
# owned by the Keycloak login work); their names are variables until that
# change is proved.

# Made by tofu/keycloak. The plan fails here until that stack is applied.
data "cloudflare_zero_trust_access_identity_providers" "all" {
  account_id = var.account_id
}

locals {
  sign_in = one([for p in data.cloudflare_zero_trust_access_identity_providers.all.result : p.id if p.type == "oidc" && p.name == "Arc Forge sign-in"])

  people_paths = [for p in var.people_paths : "${var.hostname}${p}"]
}

# People: Arc Forge sign-in, AND the router admin group, AND a security key.
# Each require rule must match; the include only names the login method.
resource "cloudflare_zero_trust_access_policy" "admins" {
  account_id       = var.account_id
  name             = "ClawRouter admins: Arc Forge sign-in with a security key"
  decision         = "allow"
  session_duration = "1h"
  include          = [{ login_method = { id = local.sign_in } }]
  require = [
    { oidc = { claim_name = var.group_claim, claim_value = var.admin_group_path, identity_provider_id = local.sign_in } },
    { oidc = { claim_name = var.factor_claim, claim_value = var.factor_value, identity_provider_id = local.sign_in } },
  ]

  lifecycle {
    precondition {
      condition     = local.sign_in != null
      error_message = "No Access login method named \"Arc Forge sign-in\": apply tofu/keycloak first."
    }
  }
}

# Machines: the one service token that prod-forge-gateway holds, root only,
# in /etc/arcforge/secrets/platform/clawrouter/admin.json (#1167).
resource "cloudflare_zero_trust_access_service_token" "gateway" {
  account_id = var.account_id
  name       = "ClawRouter admin: prod-forge-gateway"
  duration   = "2160h"
}

resource "cloudflare_zero_trust_access_policy" "gateway" {
  account_id = var.account_id
  name       = "ClawRouter admin: gateway service token only"
  decision   = "non_identity"
  include    = [{ service_token = { token_id = cloudflare_zero_trust_access_service_token.gateway.id } }]
}

resource "cloudflare_zero_trust_access_application" "people" {
  account_id   = var.account_id
  type         = "self_hosted"
  name         = "ClawRouter dashboard"
  domain       = local.people_paths[0]
  destinations = [for u in local.people_paths : { type = "public", uri = u }]

  # Only Arc Forge sign-in, with no chooser.
  allowed_idps              = [local.sign_in]
  auto_redirect_to_identity = true

  app_launcher_visible       = false
  http_only_cookie_attribute = true
  session_duration           = "1h"

  policies = [
    { id = cloudflare_zero_trust_access_policy.admins.id, precedence = 1 },
  ]
}

resource "cloudflare_zero_trust_access_application" "admin" {
  account_id = var.account_id
  type       = "self_hosted"
  name       = "ClawRouter admin interface"
  domain     = "${var.hostname}/v1/admin"
  destinations = [{
    type = "public"
    uri  = "${var.hostname}/v1/admin"
  }]

  allowed_idps               = [local.sign_in]
  app_launcher_visible       = false
  http_only_cookie_attribute = true
  session_duration           = "1h"

  policies = [
    { id = cloudflare_zero_trust_access_policy.gateway.id, precedence = 1 },
    { id = cloudflare_zero_trust_access_policy.admins.id, precedence = 2 },
  ]
}
