locals {
  account = "fdc03af65091401927c0557d895df743"
  name    = "clawrouter-staging"
  classes = {
    ACCESS_CONTROL    = "PolicyBindingIndexObject"
    USAGE_LEDGER      = "UsageLedgerObject"
    BUDGET_LEDGER     = "BudgetLedgerObject"
    GRANT_CREDENTIALS = "GrantCredentialObject"
    CONTENT_CLEANUP   = "ContentArchiveCleanupObject"
  }
  artifact = "${path.module}/bundle/index.js"
}
variable "serve_dashboard" {
  type    = bool
  default = false
}
variable "staff_public_key" {
  type = object({ kid = string, x = string, y = string })
  validation {
    condition     = length(var.staff_public_key.kid) > 0 && alltrue([for v in [var.staff_public_key.x, var.staff_public_key.y] : can(regex("^[A-Za-z0-9_-]{43}$", v))])
    error_message = "Pin the Staff ES256 public signing key."
  }
}
variable "reviewed_sha256" {
  type = string
  validation {
    condition     = can(regex("^[a-f0-9]{64}$", var.reviewed_sha256))
    error_message = "Supply the reviewed staging artifact digest."
  }
}
resource "cloudflare_workers_kv_namespace" "policy" {
  account_id = local.account
  title      = "clawrouter-staging-policy"
}
resource "cloudflare_queue" "usage" {
  account_id = local.account
  queue_name = "clawrouter-staging-usage"
}
resource "cloudflare_queue" "failed" {
  account_id = local.account
  queue_name = "clawrouter-staging-failed"
}
resource "cloudflare_workers_script" "stage" {
  account_id          = local.account
  script_name         = local.name
  content_file        = local.artifact
  content_sha256      = var.reviewed_sha256
  main_module         = "index.js"
  compatibility_date  = "2026-06-05"
  compatibility_flags = ["enable_request_signal"]
  observability       = { enabled = false }
  logpush             = false
  migrations          = { new_tag = "stage-v1", new_sqlite_classes = values(local.classes) }
  bindings = concat([for k, v in local.classes : { type = "durable_object_namespace", name = k, class_name = v }], [
    { type = "plain_text", name = "LARGE_HTTP_ENABLED", text = "0" },
    { type = "plain_text", name = "LARGE_HTTP_INGRESS_ENABLED", text = "0" },
    { type = "plain_text", name = "CLAWROUTER_DEPLOY_ENV", text = "staging" },
    { type = "plain_text", name = "CLAWROUTER_CONTENT_RETENTION_DEFAULT", text = "false" },
    { type = "plain_text", name = "STAFF_KEY", text = jsonencode(var.staff_public_key) },
    { type = "plain_text", name = "STAGE_RELEASE", text = var.reviewed_sha256 },
    { type = "kv_namespace", name = "POLICY_KV", namespace_id = cloudflare_workers_kv_namespace.policy.id },
    { type = "queue", name = "USAGE_QUEUE", queue_name = cloudflare_queue.usage.queue_name }
  ])
  lifecycle {
    precondition {
      condition     = try(filesha256(local.artifact), "") == var.reviewed_sha256
      error_message = "Missing or mismatched reviewed staging artifact."
    }
  }
}
resource "cloudflare_queue_consumer" "stage" {
  account_id        = local.account
  queue_id          = cloudflare_queue.usage.queue_id
  script_name       = cloudflare_workers_script.stage.script_name
  type              = "worker"
  dead_letter_queue = cloudflare_queue.failed.queue_name
  settings          = { batch_size = 10, max_retries = 3, max_wait_time_ms = 5000 }
}
resource "cloudflare_workers_script_subdomain" "stage" {
  account_id       = local.account
  script_name      = cloudflare_workers_script.stage.script_name
  enabled          = false
  previews_enabled = false
}
data "cloudflare_zone" "site" {
  count  = var.serve_dashboard ? 1 : 0
  filter = { name = "arcforge.au" }
}
resource "cloudflare_workers_custom_domain" "stage" {
  count      = var.serve_dashboard ? 1 : 0
  account_id = local.account
  zone_id    = data.cloudflare_zone.site[0].zone_id
  hostname   = "clawrouter-staging.arcforge.au"
  service    = cloudflare_workers_script.stage.script_name
  depends_on = [cloudflare_workers_script_subdomain.stage]
}
