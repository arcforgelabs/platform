# Security settings for the zone (platform#191 lane F, #203). DNS records are
# not here: GitOps step 5 imports them (#20, #199). This stack owns DNSSEC and
# the zone-wide TLS settings.

data "cloudflare_zone" "site" {
  filter = {
    name = var.zone_name
  }
}

# Google can recover a locked-out arcforge.au Super admin by DNS proof, so a
# forged answer for these records is a Tier 0 risk (#203). DNSSEC signs the
# zone; it protects a resolver only after Samuel adds the DS record at the
# registrar (VentraIP). Until then the status stays "pending".
resource "cloudflare_zone_dnssec" "site" {
  zone_id = data.cloudflare_zone.site.zone_id
  status  = "active"
}

locals {
  # Zone-wide: every host in the zone gets these.
  settings = {
    min_tls_version          = "1.2"
    tls_1_3                  = "on"
    always_use_https         = "on"
    automatic_https_rewrites = "on"
    ssl                      = var.ssl_mode
  }
}

resource "cloudflare_zone_setting" "site" {
  for_each = local.settings

  zone_id    = data.cloudflare_zone.site.zone_id
  setting_id = each.key
  value      = each.value
}
