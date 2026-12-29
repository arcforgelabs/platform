# clawrouter-access: the Cloudflare Access locks in front of ClawRouter, the
# one shared model router (plan: thread "Secure ClawRouter behind YubiKey";
# a read-only check of the live rules comes first).
#
#   admin door   one Access app, "ClawRouter Console", on the five upstream
#                paths (/dashboard/*, /v1/session*, /v1/playground/*,
#                /v1/admin/*, /v1/oauth/callback)
#                -> the staff gateway token and optional private Staff policy.
#   model door   every other /v1 path: no Access app. The router checks the
#                box's own router key, policy and budget on each call.
#
# Samuel, 13 November 2026: only the high-level admin sign-in (staff Keycloak)
# and its security gateways may reach router admin and ownership. The team
# server is a customer, with the same tooling and no infrastructure access.
# Every owner role, and every admin role on a serious server, needs a
# YubiKey: staff reach the gateway through the staff Keycloak with one.

# The service token of prod-forge-gateway. No file there holds a copy:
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

# The hand-built app on the router (#1196 plan, 14 Nov 2026) comes into this
# stack with its ID, so its audience tag stays the same and the router (which
# checks that tag) needs no change. The apply changes only its policies: the
# three hand-made ones (people, service tokens, Samuel's security key) are
# taken off, and initially only the gateway token is left. The three policies stay in
# the account, unattached, until a later delete (no hard delete here).
# OpenTofu tests cannot import (mock providers), so they set adopt_console to
# false; every real plan and apply has it true.
import {
  for_each = var.adopt_console ? toset([var.console_app_id]) : toset([])
  to       = cloudflare_zero_trust_access_application.console
  id       = "accounts/${var.account_id}/${each.value}"
}

resource "cloudflare_zero_trust_access_application" "console" {
  account_id   = var.account_id
  type         = "self_hosted"
  name         = "ClawRouter Console"
  domain       = "${var.hostname}${var.console_paths[0]}"
  destinations = [for p in var.console_paths : { type = "public", uri = "${var.hostname}${p}" }]

  app_launcher_visible       = false
  http_only_cookie_attribute = true
  session_duration           = "1h"

  lifecycle {
    precondition {
      condition     = !var.attach_workspace_console || (var.prepare_workspace_console && local.staff_console)
      error_message = "Keep Staff and the separate Workspace status route during migration."
    }
    precondition {
      condition     = !local.staff_console || local.staff_email_matches
      error_message = "Supply the exact approved Staff account."
    }
    precondition {
      condition = !local.staff_console || (
        local.staff_provider_matches &&
        var.hostname == "clawrouter.arcforge.au" &&
        var.account_id == "fdc03af65091401927c0557d895df743" &&
        var.console_app_id == "5a041ac0-421f-42cb-9051-800d1ac097b8" &&
        toset(var.console_paths) == toset(["/dashboard/*", "/v1/session*", "/v1/playground/*", "/v1/admin/*", "/v1/oauth/callback"])
      )
      error_message = "Only the reviewed private Staff provider and production console may be paired."
    }
  }

  allowed_idps = local.staff_console ? concat([var.clawrouter_staff_idp], var.attach_workspace_console ? [local.workspace_console_idp] : []) : null
  policies = concat([
    { id = cloudflare_zero_trust_access_policy.gateway.id, precedence = 1 },
    ], local.staff_console ? [{ id = cloudflare_zero_trust_access_policy.samuel[0].id, precedence = 2 }] : [],
  var.attach_workspace_console && var.prepare_workspace_console ? [{ id = cloudflare_zero_trust_access_policy.workspace_console["admin"].id, precedence = 3 }] : [])
}

# Read only: every Access app on the router's host, so that the plan itself
# lists hand-built apps. A hand-built app on a people or admin
# path can open it more widely than this stack; one on a model path can lock
# the boxes out. Each one must be imported here or deleted in the Deploy
# record before the apply.
data "cloudflare_zero_trust_access_applications" "all" {
  account_id = var.account_id
  max_items  = 1000
}

locals {
  # By ID, not by name: a second app with the same name is still a stop.
  managed_app_ids = [var.console_app_id]

  apps_on_host = [
    for a in data.cloudflare_zero_trust_access_applications.all.result : {
      id       = a.id
      name     = a.name
      paths    = distinct(compact(concat([a.domain], [for d in coalesce(a.destinations, []) : try(d.uri, null)])))
      policies = [for p in coalesce(a.policies, []) : p.name]
    }
    if anytrue([for u in concat([coalesce(a.domain, "")], [for d in coalesce(a.destinations, []) : coalesce(try(d.uri, null), "")]) : startswith(u, var.hostname)])
  ]

  unmanaged_apps = [for a in local.apps_on_host : a if !contains(local.managed_app_ids, a.id)]
}

check "no_hand_built_app_on_host" {
  assert {
    condition     = length(local.unmanaged_apps) == 0
    error_message = "Hand-built Access apps on ${var.hostname}: ${jsonencode(local.unmanaged_apps)}. Import each one here or delete it in the Deploy record before the apply."
  }
}
