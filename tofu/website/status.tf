# Public status has its own origin and no website bindings or credentials.
resource "cloudflare_workers_script" "status" {
  account_id         = var.account_id
  script_name        = "arcforge-status"
  content_file       = "${path.module}/worker/status.mjs"
  content_sha256     = filesha256("${path.module}/worker/status.mjs")
  main_module        = "status.mjs"
  compatibility_date = "2026-11-01"
}

resource "cloudflare_workers_custom_domain" "status" {
  account_id = var.account_id
  zone_id    = data.cloudflare_zone.site.zone_id
  hostname   = "status.arcforge.au"
  service    = cloudflare_workers_script.status.script_name
}
