# crabbox-coordinator: the stock Crabbox coordinator (broker) at
# crabbox.arcforge.au (platform#504). It knows which test machines are online
# and hands out leases; X Forge offers its spare capacity to it with
# `crabbox serve`. It runs on Cloudflare, so it stays up when X Forge is down.
#
#   gateway or agent (crabbox CLI)
#     -> Cloudflare Access app "Crabbox coordinator" (service token only)
#     -> Worker arcforge-crabbox-coordinator (shared bearer token)
#     -> Durable Objects FLEET and SERVE_RELAY (lease state, SQLite)
#   X Forge (crabbox serve) -> same route, heartbeat every 2 s
#
# Stock upstream only: the Worker is the openclaw/crabbox worker/ build named
# in bundle/RELEASE, with its upstream bindings, migrations and cron. No
# GitHub sign-in: Access lets in only our service token, and the Worker
# checks the shared token (upstream docs/features/broker-auth-routing.md).

# The shared and admin bearer tokens and the session secret. They live in
# this stack's encrypted state, so the stack is `main` in
# platform_plan_stacks (no pull request code ever plans it).
resource "random_password" "shared_token" {
  length  = 48
  special = false
}

resource "random_password" "admin_token" {
  length  = 48
  special = false
}

resource "random_password" "session_secret" {
  length  = 64
  special = false
}

# Machines only. "cli" is the serve agent's token on X Forge (its name is
# kept so the live token is not replaced). Each caller host has its own
# token, so one caller can be cut off at Access alone. The coordinator's
# shared token stays one for all: stock Crabbox has no per-caller token.
resource "cloudflare_zero_trust_access_service_token" "cli" {
  account_id = var.account_id
  name       = "Crabbox coordinator CLI"
  duration   = "2160h"
}

resource "cloudflare_zero_trust_access_service_token" "caller" {
  for_each   = var.callers
  account_id = var.account_id
  name       = "Crabbox coordinator caller ${each.key}"
  duration   = "2160h"
}

resource "cloudflare_zero_trust_access_policy" "cli" {
  account_id = var.account_id
  name       = "Crabbox coordinator: CLI service token only"
  decision   = "non_identity"
  include    = [for id in local.access_token_ids : { service_token = { token_id = id } }]
}

locals {
  access_token_ids = concat(
    [cloudflare_zero_trust_access_service_token.cli.id],
    [for name in sort(tolist(var.callers)) : cloudflare_zero_trust_access_service_token.caller[name].id],
  )
}

# The app exists before the address does, so the coordinator is never open.
resource "cloudflare_zero_trust_access_application" "coordinator" {
  account_id = var.account_id
  type       = "self_hosted"
  name       = "Crabbox coordinator"
  domain     = var.hostname
  destinations = [{
    type = "public"
    uri  = var.hostname
  }]

  app_launcher_visible = false
  session_duration     = "24h"

  policies = [
    { id = cloudflare_zero_trust_access_policy.cli.id, precedence = 1 },
  ]
}

locals {
  bundle = var.bundle_dir == "" ? {} : { coordinator = var.bundle_dir }

  # Upstream worker/wrangler.jsonc vars that our deployment needs. No cloud
  # provider is set up, so serve is the only capacity.
  vars = {
    CRABBOX_PUBLIC_URL                = "https://${var.hostname}"
    CRABBOX_DEFAULT_ORG               = "arcforge"
    CRABBOX_SHARED_OWNER              = var.owner
    CRABBOX_SERVE_ALLOWED_OWNERS      = var.owner
    CRABBOX_ACCESS_TEAM_DOMAIN        = "${var.team_name}.cloudflareaccess.com"
    CRABBOX_ACCESS_AUD                = cloudflare_zero_trust_access_application.coordinator.aud
    CRABBOX_RUN_RETENTION_DAYS        = "30"
    CRABBOX_MAX_ACTIVE_LEASES         = "8"
    CRABBOX_MAX_ACTIVE_LEASES_PER_ORG = "8"
    CRABBOX_MAX_MONTHLY_USD           = "20"
    CRABBOX_MAX_MONTHLY_USD_PER_ORG   = "20"
  }
}

resource "cloudflare_workers_script" "coordinator" {
  for_each = local.bundle

  account_id          = var.account_id
  script_name         = "arcforge-crabbox-coordinator"
  content_file        = "${each.value}/index.js"
  content_sha256      = filesha256("${each.value}/index.js")
  main_module         = "index.js"
  compatibility_date  = "2026-04-30"
  compatibility_flags = ["nodejs_compat"]

  assets = {
    directory = "${each.value}/public"
  }

  # The values the API keeps once logs are on. Unset, every plan shows them
  # going to null (Deploy #517).
  observability = {
    enabled            = true
    head_sampling_rate = 1
    logs = {
      enabled            = true
      head_sampling_rate = 1
      invocation_logs    = true
      persist            = true
    }
    traces = {
      enabled            = false
      head_sampling_rate = 1
      persist            = true
    }
  }

  # The upstream Durable Object classes, as SQLite classes (upstream
  # migrations v1 and serve-relay-v1, in one step on a new script).
  migrations = {
    new_tag            = "serve-relay-v1"
    new_sqlite_classes = ["FleetDurableObject", "ServeRelayDurableObject"]
  }

  bindings = concat(
    [
      { type = "durable_object_namespace", name = "FLEET", class_name = "FleetDurableObject" },
      { type = "durable_object_namespace", name = "SERVE_RELAY", class_name = "ServeRelayDurableObject" },
      { type = "version_metadata", name = "CF_VERSION_METADATA" },
      { type = "secret_text", name = "CRABBOX_SHARED_TOKEN", text = random_password.shared_token.result },
      { type = "secret_text", name = "CRABBOX_ADMIN_TOKEN", text = random_password.admin_token.result },
      { type = "secret_text", name = "CRABBOX_SESSION_SECRET", text = random_password.session_secret.result },
    ],
    [for k, v in local.vars : { type = "plain_text", name = k, text = v }],
  )

  # Cloudflare fills in the Durable Object namespace ids, and provider 5.27.0
  # then plans them as unknown on every run (Deploy #517). FLEET and
  # SERVE_RELAY are the first two bindings above.
  lifecycle {
    ignore_changes = [bindings[0].namespace_id, bindings[1].namespace_id]
  }
}

# Upstream's maintenance schedule (lease expiry and cleanup).
resource "cloudflare_workers_cron_trigger" "coordinator" {
  for_each = local.bundle

  account_id  = var.account_id
  script_name = cloudflare_workers_script.coordinator["coordinator"].script_name
  schedules   = [{ cron = "*/15 * * * *" }]
}

# Only the Access-protected address: no workers.dev route.
resource "cloudflare_workers_script_subdomain" "coordinator" {
  for_each = local.bundle

  account_id       = var.account_id
  script_name      = cloudflare_workers_script.coordinator["coordinator"].script_name
  enabled          = false
  previews_enabled = false
}

data "cloudflare_zone" "site" {
  filter = {
    name = var.zone_name
  }
}

resource "cloudflare_workers_custom_domain" "coordinator" {
  for_each = var.serve_hostname ? local.bundle : {}

  account_id = var.account_id
  zone_id    = data.cloudflare_zone.site.zone_id
  hostname   = var.hostname
  service    = cloudflare_workers_script.coordinator["coordinator"].script_name

  depends_on = [cloudflare_zero_trust_access_application.coordinator]
}
