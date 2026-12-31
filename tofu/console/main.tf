# console: the Platform console at platform.arcforge.au. The
# console code is in ui/ (moved from arcforgelabs/console); this stack holds the parts
# that need our keys or customer data:
#
#   person -> Cloudflare Access (Arc Forge sign-in, tofu/keycloak)
#          -> Worker arcforge-console (checks Cf-Access-Jwt-Assertion)
#          -> KV CLAWS, key "claws": the claws each person may open
#
# With console_signin on (signin.tf, platform#1927), Access covers only
# /api/staff, and the Worker signs customers in at Keycloak itself.
#
# The Worker filters claws per person, so the Access app lets in anyone who
# signed in through Arc Forge sign-in. People may make their own sign-in
# when tofu/keycloak turns self sign-up on (self_registration_enabled); a new
# person sees no claw until an account gives them one.

locals {
  files = fileset(var.customers_dir, "*.yaml")

  customers = {
    for f in local.files :
    trimsuffix(f, ".yaml") => yamldecode(file("${var.customers_dir}/${f}"))
  }

  # The console's claw list, one record per box (customers/README.md,
  # version 2). Names and staff addresses only: no secret. An Arc Forge
  # sign-in box names its account and no emails: its user list is the
  # account's box groups in Keycloak. An email_code box keeps its addresses.
  claws = flatten([
    for k, c in local.customers : [
      for b, box in try(c.boxes, { (k) = {} }) : merge(
        {
          name     = b
          label    = try(box.agent_name, c.agent_name, b)
          hostname = "${b}.${var.claw_zone_name}"
          groups   = ["claw:${b}"]
        },
        {
          arcforge = { account = k }
          other = {
            emails        = try(c.staff.emails, [])
            email_domains = try(c.staff.email_domain, "") == "" ? [] : [c.staff.email_domain]
          }
        }[try(c.login, "") == "arcforge" ? "arcforge" : "other"]
      ) if try(box.console_listed, true)
    ]
  ])
}

# Made by tofu/keycloak. The plan fails here until that stack is applied.
data "cloudflare_zero_trust_access_identity_providers" "all" {
  account_id = var.account_id
}

locals {
  sign_in = one([for p in data.cloudflare_zero_trust_access_identity_providers.all.result : p.id if p.type == "oidc" && p.name == "Arc Forge sign-in"])

  # More specific Access destinations take precedence over the legacy
  # staff /api/high destination. Reuse this app's audience and login policy
  # for the production pilot's four Archive endpoint destinations.
  # Access also matches subpaths. The Worker rejects every other /api/high
  # path under this mode before dispatch, including Archive descendants.
  # Keep the destinations when new requests close so owners can Unarchive.
  archive_pilot_access_destinations = var.console_signin ? [] : [
    for action in ["archive", "archive-ready", "cancel-archive", "unarchive"] :
    { type = "public", uri = "${var.hostname}/api/high/claws/c235hc/${action}" }
  ]
}

resource "cloudflare_zero_trust_access_policy" "signed_in" {
  account_id       = var.account_id
  name             = "Platform console: signed in with Arc Forge sign-in"
  decision         = "allow"
  session_duration = "8h"
  # With console_signin the app covers only /api/staff, so it lets in only
  # members of the Arc Forge account: a customer who opens a staff address
  # is refused at Access, before the Worker (signin.tf).
  include = var.console_signin ? [{
    oidc = {
      claim_name           = "organization"
      claim_value          = var.staff_account_id
      identity_provider_id = local.sign_in
    }
  }] : [{ login_method = { id = local.sign_in } }]

  lifecycle {
    precondition {
      condition     = local.sign_in != null
      error_message = "No Access login method named \"Arc Forge sign-in\": apply tofu/keycloak first."
    }
  }
}

# The app exists before the address does, so the console is never open.
resource "cloudflare_zero_trust_access_application" "console" {
  account_id = var.account_id
  type       = "self_hosted"
  name       = "Platform console"
  # The whole console, or only /api/staff once console_signin is on
  # (signin.tf).
  domain = local.console_access_path
  destinations = concat([{
    type = "public"
    uri  = local.console_access_path
  }], local.archive_pilot_access_destinations)

  allowed_idps              = [local.sign_in]
  auto_redirect_to_identity = true

  app_launcher_visible       = false
  http_only_cookie_attribute = true
  session_duration           = "8h"

  policies = [
    { id = cloudflare_zero_trust_access_policy.signed_in.id, precedence = 1 },
  ]

  lifecycle {
    precondition {
      condition     = !var.console_signin || local.accounts_on
      error_message = "console_signin needs the account routes (keycloak_issuer and the console-accounts secret): the Worker signs people in with them."
    }
    precondition {
      condition     = !var.console_signin || var.staff_account_id != ""
      error_message = "console_signin needs staff_account_id: the staff Access app lets in only that account's members."
    }
    precondition {
      condition     = length(var.box_archive_ids) == 0 || (local.accounts_on && trimspace(var.keycloak_issuer) != "")
      error_message = "Archive needs the account routes and a Keycloak issuer."
    }
  }
}

resource "cloudflare_workers_kv_namespace" "claws" {
  account_id = var.account_id
  title      = "arcforge-console-claws"
}

resource "cloudflare_workers_kv" "claws" {
  account_id   = var.account_id
  namespace_id = cloudflare_workers_kv_namespace.claws.id
  key_name     = "claws"
  # Customer boxes, then Arc Forge's own boxes (internal.tf).
  value = length(var.console_listing_preserve) == 0 ? jsonencode(concat(local.claws, local.internal_claws)) : jsonencode(concat(
    var.console_listing_preserve,
    [for claw in local.claws : claw if claw.name == "b2ka0z" && !contains([for old in var.console_listing_preserve : old.name], claw.name)]
  ))

  lifecycle {
    precondition {
      condition = length(var.console_listing_preserve) == 0 || length([
        for claw in local.claws : claw if claw.name == "b2ka0z" && try(claw.account, "") == "c235hc"
      ]) == 1
      error_message = "The fixed listing needs exactly one source box in its expected account."
    }
  }
}

# The console Worker, from a reviewed build of ui/. The build runs on a
# GitHub-hosted runner, never on the gateway (no npm with our keys). The apply
# takes the bundle in bundle/, which CI rebuilds from ui/ at the same commit
# and compares file by file (README, Deploy the Worker). Unset: no Worker.
locals {
  bundle = var.console_bundle_dir == "" ? {} : { console = var.console_bundle_dir }
}

resource "cloudflare_workers_script" "console" {
  for_each = local.bundle

  account_id         = var.account_id
  script_name        = "arcforge-console"
  content_file       = "${each.value}/dist-worker/index.js"
  content_sha256     = filesha256("${each.value}/dist-worker/index.js")
  main_module        = "index.js"
  compatibility_date = "2026-10-01"
  # The bundle imports node:buffer and node:stream (postgres.js,
  # ui/worker/pg/hyperdrive.ts); without this the upload is refused.
  compatibility_flags = ["nodejs_compat"]

  migrations = var.target2_pair == null ? null : {
    new_tag            = var.target2_pair.phase == "retire" ? "target2-retired" : "target2-v1"
    old_tag            = var.target2_pair.phase == "retire" ? "target2-v1" : null
    new_sqlite_classes = var.target2_pair.phase == "connect" ? ["Target2Pair"] : null
    deleted_classes    = var.target2_pair.phase == "retire" ? ["Target2Pair"] : null
  }

  assets = {
    directory = "${each.value}/dist"
    config = {
      # Uniform document CSP also covers reloads and SPA payment transitions.
      run_worker_first   = ["/*"]
      not_found_handling = "single-page-application"
    }
  }

  # ASSETS: the Worker hands every path it does not own back to the static
  # assets.
  bindings = concat([
    { type = "assets", name = "ASSETS" },
    { type = "kv_namespace", name = "CLAWS", namespace_id = cloudflare_workers_kv_namespace.claws.id },
    { type = "plain_text", name = "ACCESS_TEAM_DOMAIN", text = "https://${var.team_name}.cloudflareaccess.com" },
    { type = "plain_text", name = "ACCESS_AUD", text = cloudflare_zero_trust_access_application.console.aud },
    # The person's account pages at the sign-in service: the console's
    # "Sign-in and security" page opens Signing in there.
    { type = "plain_text", name = "ACCOUNTS_URL", text = var.accounts_url },
  ], local.account_bindings, local.runner_bindings, local.preview_bindings, local.order_db_bindings, local.checkout_bindings, local.payg_test_bindings, local.dev_credit_bindings, local.target2_bindings, local.credit_bindings, local.error_bindings, local.legal_bindings, local.export_bindings, local.step_up_bindings, local.resize_bindings, local.support_desk_bindings, local.chatwoot_bridge_bindings, local.chatwoot_bridge_destination_bindings, local.support_runtime_bindings, local.box_status_bindings, local.pg_bindings, local.backup_bindings, local.signin_bindings, local.self_hosted_bindings, local.agent_service_bindings)

  lifecycle {
    precondition {
      condition = var.target2_pair == null ? true : local.target2_box == 1 ? try(
        var.order_runner_api && var.payg_test.account == "cmanat" &&
        var.payg_test.order == var.target2_pair.order && var.payg_test.candidate == var.target2_pair.candidate &&
      var.payg_test.uid != var.target2_pair.hold && var.hostname == "platform.arcforge.au", false) : var.payg_test == null
      error_message = "Only the exact prepaid Target 2 order can connect. Disconnect with PAYG disabled before retirement."
    }
    precondition {
      condition = var.dev_credit == null ? true : try(
        var.hostname == "platform.arcforge.au" && var.console_signin && var.order_db_bound && var.order_runner_api &&
        var.dev_credit.order_id == var.dev_credit_store_order &&
        var.dev_credit.database == cloudflare_d1_database.dev_credit[0].id &&
        var.dev_credit.database != cloudflare_d1_database.orders[0].id &&
      var.payg_test == null && var.sandbox_order == null, false)
      error_message = "Dev credit requires an isolated store, authenticated Console and runner, and no sandbox order."
    }
    precondition {
      condition = var.payg_test == null ? true : try(
        var.checkout_open && var.order_db_bound && var.order_runner_api && !var.credits && var.sandbox_order == null &&
        var.payg_test.database != cloudflare_d1_database.orders[0].id &&
        var.sandbox_checkout_key == "" && var.sandbox_webhook_secret == "" &&
        can(regex("^rk_test_[A-Za-z0-9]{20,200}$", var.payg_test_stripe)) && var.payg_test_stripe != var.stripe_secret_key &&
        can(regex("^whsec_[A-Za-z0-9]{20,200}$", var.payg_test_signature)) && var.payg_test_signature != var.stripe_webhook_secret &&
        can(regex("^[!-~]{16,512}$", var.payg_test_meter)) && !can(regex("^(sk|rk|pk|whsec)[_-]", var.payg_test_meter)) &&
      var.payg_test_meter != var.metronome_api_key, false)
      error_message = "The prepaid trial requires isolated test bindings, authenticated runner and no other sandbox offer."
    }
    precondition {
      condition = var.support_runtime == null ? true : try(one([
        for box in jsondecode(cloudflare_workers_kv.claws.value) : box.account
        if box.name == var.support_runtime.box
      ]) == var.staff_account_id, false)
      error_message = "The draft box must identify exactly one computer in the staff account inventory."
    }
  }
}

# Error reports: the page and the Worker send errors to Sentry through the
# Worker's /api/errors route (ui/worker/errors.ts), which strips anything
# that can name a person. Grafana reads the Sentry project and alerts. The
# route also needs CONSOLE_ORIGIN: the account routes bind it, and without
# them it is bound here, so page reports are not refused. Empty: no binding,
# and nothing leaves the Worker.
locals {
  error_bindings = var.sentry_dsn == "" ? [] : concat([
    { type = "plain_text", name = "SENTRY_DSN", text = var.sentry_dsn },
    ], local.accounts_on ? [] : [
    { type = "plain_text", name = "CONSOLE_ORIGIN", text = "https://${var.hostname}" },
  ])
}

data "cloudflare_zone" "site" {
  filter = {
    name = var.zone_name
  }
}

# The address, only after the Access app is in place (it is made first) and
# the Worker exists. Cloudflare makes the proxied DNS record and certificate.
resource "cloudflare_workers_custom_domain" "console" {
  for_each = var.serve_hostname ? local.bundle : {}

  account_id = var.account_id
  zone_id    = data.cloudflare_zone.site.zone_id
  hostname   = var.hostname
  service    = cloudflare_workers_script.console["console"].script_name

  depends_on = [cloudflare_zero_trust_access_application.console]
}

# The file name is the client ID, so they can never disagree.
check "file_names" {
  assert {
    condition     = alltrue([for k, c in local.customers : try(c.id, k) == k])
    error_message = "A customer file's id field differs from its file name."
  }
}

# The online light (ui/worker/box-status.ts): the Worker reads each box's
# status series from Grafana with tofu/grafana's box-status-read token, which
# sees only those series. `platform-console box-status-values` places it in
# apply/console.env. Empty: no binding, and the console shows status unknown.
variable "box_status_read" {
  type        = string
  description = "JSON {url, user, token}: tofu/grafana output box_status_read. Secret: apply/console.env only."
  sensitive   = true
  default     = ""
}

locals {
  box_status_bindings = nonsensitive(var.box_status_read != "") ? [
    { type = "secret_text", name = "BOX_STATUS_READ", text = var.box_status_read },
  ] : []
}
