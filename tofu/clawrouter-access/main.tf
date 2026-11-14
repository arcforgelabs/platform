# clawrouter-access: the Cloudflare Access locks in front of ClawRouter, the
# one shared model router (plan: thread "Secure ClawRouter behind YubiKey";
# read-only check of the live rules: platform#1173).
#
#   admin door   /v1/admin, and the people paths /dashboard, /v1/session,
#                /v1/playground, /v1/oauth/callback
#                -> only the staff gateway's service token (#1167). No person
#                   signs in here from the internet.
#   model door   every other /v1 path: no Access app. The router checks the
#                box's own router key, policy and budget on each call.
#
# Samuel, 13 November 2026: only the high-level admin sign-in (staff Keycloak)
# and its security gateways may reach router admin and ownership. The team
# server is a customer, with the same tooling and no infrastructure access.
# Every owner role, and every admin role on a serious server, needs a
# YubiKey: staff reach the gateway through the staff Keycloak with one.

locals {
  people_paths = [for p in var.people_paths : "${var.hostname}${p}"]
}

# The one service token of prod-forge-gateway. No file there holds a copy:
# platform-clawrouter (#1167) reads it from this stack's outputs at run time.
resource "cloudflare_zero_trust_access_service_token" "gateway" {
  account_id = var.account_id
  name       = "ClawRouter admin: prod-forge-gateway"
  duration   = "2160h"
}

resource "cloudflare_zero_trust_access_policy" "gateway" {
  account_id = var.account_id
  name       = "ClawRouter admin: staff gateway service token only"
  decision   = "non_identity"
  include    = [{ service_token = { token_id = cloudflare_zero_trust_access_service_token.gateway.id } }]
}

# The dashboard paths: a browser on the internet gets no sign-in page, only
# a refusal. The router itself still wants its own Access session there.
resource "cloudflare_zero_trust_access_application" "people" {
  account_id   = var.account_id
  type         = "self_hosted"
  name         = "ClawRouter dashboard"
  domain       = local.people_paths[0]
  destinations = [for u in local.people_paths : { type = "public", uri = u }]

  app_launcher_visible       = false
  http_only_cookie_attribute = true
  session_duration           = "1h"

  policies = [
    { id = cloudflare_zero_trust_access_policy.gateway.id, precedence = 1 },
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

  app_launcher_visible       = false
  http_only_cookie_attribute = true
  session_duration           = "1h"

  policies = [
    { id = cloudflare_zero_trust_access_policy.gateway.id, precedence = 1 },
  ]
}

# Read only: every Access app on the router's host, so that the plan itself
# lists hand-built apps (platform#1173). A hand-built app on a people or admin
# path can open it more widely than this stack; one on a model path can lock
# the boxes out. Each one must be imported here or deleted in the Deploy
# record before the apply.
data "cloudflare_zero_trust_access_applications" "all" {
  account_id = var.account_id
  max_items  = 1000
}

locals {
  managed_app_names = ["ClawRouter dashboard", "ClawRouter admin interface"]

  apps_on_host = [
    for a in data.cloudflare_zero_trust_access_applications.all.result : {
      id       = a.id
      name     = a.name
      paths    = distinct(compact(concat([a.domain], [for d in coalesce(a.destinations, []) : try(d.uri, null)])))
      policies = [for p in coalesce(a.policies, []) : p.name]
    }
    if anytrue([for u in concat([coalesce(a.domain, "")], [for d in coalesce(a.destinations, []) : coalesce(try(d.uri, null), "")]) : startswith(u, var.hostname)])
  ]

  unmanaged_apps = [for a in local.apps_on_host : a if !contains(local.managed_app_names, a.name)]
}

check "no_hand_built_app_on_host" {
  assert {
    condition     = length(local.unmanaged_apps) == 0
    error_message = "Hand-built Access apps on ${var.hostname}: ${jsonencode(local.unmanaged_apps)}. Import each one here or delete it in the Deploy record before the apply (platform#1173)."
  }
}
