# Plans the stack against a fake provider: no credential, no network. Run
# from tofu/zone-security:
#   tofu init -backend=false && tofu test
# It proves what the stack asks for, not that Cloudflare accepts it.

mock_provider "cloudflare" {
  mock_data "cloudflare_zone" {
    defaults = { zone_id = "0123456789abcdef0123456789abcdef" }
  }
}

variables {
  state_passphrase = "test-passphrase-that-is-long-enough-000"
}

run "dnssec_on" {
  command = plan

  assert {
    condition     = cloudflare_zone_dnssec.site.status == "active" && cloudflare_zone_dnssec.site.zone_id == "0123456789abcdef0123456789abcdef"
    error_message = "DNSSEC is asked for on arcforge.au."
  }
}

run "tls_settings" {
  command = plan

  assert {
    condition     = cloudflare_zone_setting.site["min_tls_version"].value == "1.2" && cloudflare_zone_setting.site["tls_1_3"].value == "on"
    error_message = "TLS 1.2 is the lowest version; TLS 1.3 is on."
  }

  assert {
    condition     = cloudflare_zone_setting.site["always_use_https"].value == "on" && cloudflare_zone_setting.site["automatic_https_rewrites"].value == "on"
    error_message = "Plain HTTP is sent to HTTPS."
  }

  assert {
    condition     = cloudflare_zone_setting.site["ssl"].value == "full"
    error_message = "The default keeps the zone's live ssl mode, full."
  }

  assert {
    condition     = alltrue([for s in cloudflare_zone_setting.site : s.zone_id == "0123456789abcdef0123456789abcdef"])
    error_message = "Every setting is on arcforge.au."
  }
}

run "strict_mode_allowed" {
  command = plan

  variables {
    ssl_mode = "strict"
  }

  assert {
    condition     = cloudflare_zone_setting.site["ssl"].value == "strict"
    error_message = "strict is allowed once every proxied origin has a valid certificate."
  }
}

run "flexible_is_refused" {
  command = plan

  variables {
    ssl_mode = "flexible"
  }

  expect_failures = [var.ssl_mode]
}
