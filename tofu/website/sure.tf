# Access and tunnel ownership stay with sure-host. Never add a second origin.
resource "cloudflare_workers_script" "sure_outage" {
  account_id         = var.account_id
  script_name        = "arcforge-sure-outage"
  content_file       = "${path.module}/worker/sure-outage.mjs"
  content_sha256     = filesha256("${path.module}/worker/sure-outage.mjs")
  main_module        = "sure-outage.mjs"
  compatibility_date = "2026-11-01"
}

resource "cloudflare_workers_script_subdomain" "sure_outage" {
  account_id       = var.account_id
  script_name      = cloudflare_workers_script.sure_outage.script_name
  enabled          = false
  previews_enabled = false
}

resource "cloudflare_workers_route" "sure_outage" {
  for_each   = toset(["money.arcforge.au", "personal-money.arcforge.au"])
  zone_id    = data.cloudflare_zone.site.zone_id
  pattern    = "https://${each.key}/*"
  script     = cloudflare_workers_script.sure_outage.script_name
  depends_on = [cloudflare_workers_script_subdomain.sure_outage]
}
