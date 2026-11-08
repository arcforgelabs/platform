# Stock upstream source; Arc Forge owns only deployment, never publication credentials.
locals {
  account_id = "fdc03af65091401927c0557d895df743"
  hostname   = "octopool.arcforge.au"
  vars = merge({
    ALLOWED_GITHUB_ORG               = "arcforgelabs"
    DEFAULT_ALLOWED_OWNERS           = "arcforgelabs,openclaw"
    DEFAULT_LOGIN_POOL               = "maintainers"
    PUBLIC_REPO_TTL_SECONDS          = "30"
    PUBLIC_REPO_NEGATIVE_TTL_SECONDS = "3600"
    MAX_RESPONSE_BYTES               = "4194304"
    REQUEST_TIMEOUT_MS               = "15000"
    CLIENT_BACKEND_CONCURRENCY       = "16"
    ORG_VERIFY_TTL_SECONDS           = "86400"
    GITHUB_OAUTH_CALLBACK_ORIGIN     = "https://octopool.arcforge.au"
  }, var.oauth_client_id == "" ? {} : { GITHUB_OAUTH_CLIENT_ID = var.oauth_client_id })
}
resource "cloudflare_d1_database" "octopool" {
  account_id = local.account_id
  name       = "arcforge-octopool-wnam"
  # All three upstream DO stub factories use fixed wnam hints. Do not move D1 alone.
  primary_location_hint = "wnam"
  read_replication      = { mode = "disabled" }
  lifecycle { prevent_destroy = true }
}
# Bucket administration is bootstrap-owned: no standing account-wide R2 grant here.
resource "cloudflare_workers_script" "octopool" {
  account_id          = local.account_id
  script_name         = "arcforge-octopool"
  content_file        = "${path.module}/bundle/index.js"
  content_sha256      = filesha256("${path.module}/bundle/index.js")
  main_module         = "index.js"
  compatibility_date  = "2026-05-26"
  compatibility_flags = ["nodejs_compat"]
  observability = {
    enabled            = true
    head_sampling_rate = 1
    logs               = { enabled = true, head_sampling_rate = 1, invocation_logs = true, persist = true }
    traces             = { enabled = true, head_sampling_rate = 0.2, persist = true }
  }
  # New deployment rolls upstream v1/v2/v3 into one creation at the current tag.
  migrations = {
    new_tag            = "v3"
    new_sqlite_classes = ["PoolCoordinator", "PolicyCoordinator", "BackendAdmission"]
  }
  bindings = concat([
    { type = "durable_object_namespace", name = "POOL_COORDINATOR", class_name = "PoolCoordinator" },
    { type = "durable_object_namespace", name = "POLICY_COORDINATOR", class_name = "PolicyCoordinator" },
    { type = "durable_object_namespace", name = "BACKEND_ADMISSION", class_name = "BackendAdmission" },
    { type = "d1", name = "DB", id = cloudflare_d1_database.octopool.id },
    { type = "r2_bucket", name = "ACTIONS_LOGS", bucket_name = "arcforge-octopool-actions-logs" },
    ], [for k, v in local.vars : { type = "plain_text", name = k, text = v }],
  [for k, v in var.worker_secrets : { type = "secret_text", name = k, text = v }])
  lifecycle {
    ignore_changes = [bindings[0].namespace_id, bindings[1].namespace_id, bindings[2].namespace_id]
    precondition {
      condition     = !var.serve_hostname || (var.schema_ready && var.oauth_client_id != "" && alltrue([for k in ["OCTOPOOL_ADMIN_TOKEN", "OCTOPOOL_GITHUB_ORG_TOKEN", "GITHUB_OAUTH_CLIENT_SECRET"] : contains(keys(var.worker_secrets), k)]))
      error_message = "Keep ingress closed until migrations and dedicated credential custody are ready."
    }
  }
}
resource "cloudflare_workers_script_subdomain" "octopool" {
  account_id       = local.account_id
  script_name      = cloudflare_workers_script.octopool.script_name
  enabled          = false
  previews_enabled = false
}
resource "cloudflare_workers_cron_trigger" "octopool" {
  account_id  = local.account_id
  script_name = cloudflare_workers_script.octopool.script_name
  schedules   = var.schema_ready ? [{ cron = "17 * * * *" }] : []
}
data "cloudflare_zone" "site" {
  count  = var.serve_hostname ? 1 : 0
  filter = { name = "arcforge.au" }
}
resource "cloudflare_workers_custom_domain" "octopool" {
  count      = var.serve_hostname ? 1 : 0
  account_id = local.account_id
  zone_id    = data.cloudflare_zone.site[0].zone_id
  hostname   = local.hostname
  service    = cloudflare_workers_script.octopool.script_name
  depends_on = [cloudflare_workers_script_subdomain.octopool]
}
