mock_provider "cloudflare" {
  mock_data "cloudflare_zone" {
    defaults = { zone_id = "0123456789abcdef0123456789abcdef" }
  }
  mock_data "cloudflare_dns_records" {
    defaults = { result = [{ name = "gandalf.arcforge.au", comment = null, comment_modified_on = null, content = null, created_on = null, data = null, id = null, meta = null, modified_on = null, priority = null, private_routing = null, proxiable = null, proxied = null, settings = null, tags = null, tags_modified_on = null, ttl = null, type = null }] }
  }
}

variables {
  state_passphrase = "synthetic-passphrase-for-offline-proof-1164"
}

run "gandalf_has_its_own_widget_name" {
  command = plan

  assert {
    condition = (
      data.cloudflare_zone.site.filter.name == "arcforge.au" &&
      cloudflare_dns_record.gandalf_widgets.zone_id == "0123456789abcdef0123456789abcdef" &&
      cloudflare_dns_record.gandalf_widgets.name == "gandalf-widgets.arcforge.au" &&
      cloudflare_dns_record.gandalf_widgets.type == "CNAME" &&
      cloudflare_dns_record.gandalf_widgets.content == "6597e99e-3abb-4856-a430-f5b984eabc82.cfargotunnel.com" &&
      cloudflare_dns_record.gandalf_widgets.proxied &&
      cloudflare_dns_record.gandalf_widgets.ttl == 1
    )
    error_message = "Only the separate, proxied Gandalf sandbox name belongs on this tunnel."
  }
}

run "gandalf_rules_come_from_code" {
  command = plan

  assert {
    condition = (
      cloudflare_zero_trust_tunnel_cloudflared_config.gandalf.account_id == "fdc03af65091401927c0557d895df743" &&
      cloudflare_zero_trust_tunnel_cloudflared_config.gandalf.tunnel_id == "6597e99e-3abb-4856-a430-f5b984eabc82" &&
      cloudflare_zero_trust_tunnel_cloudflared_config.gandalf.source == "cloudflare" &&
      jsonencode([for rule in cloudflare_zero_trust_tunnel_cloudflared_config.gandalf.config.ingress : [rule.hostname, rule.service]]) ==
      jsonencode([["gandalf.arcforge.au", "http://127.0.0.1:19189"], ["gandalf-widgets.arcforge.au", "http://127.0.0.1:19190"],
      [null, "http_status:404"]])
    )
    error_message = "Gandalf's tunnel takes exactly chat, the sandbox and a 404, from code."
  }
}

run "another_name_on_the_tunnel_stops_the_plan" {
  command = plan

  override_data {
    target = data.cloudflare_dns_records.gandalf_tunnel
    values = { result = [{ name = "gandalf.arcforge.au", comment = null, comment_modified_on = null, content = null, created_on = null, data = null, id = null, meta = null, modified_on = null, priority = null, private_routing = null, proxiable = null, proxied = null, settings = null, tags = null, tags_modified_on = null, ttl = null, type = null }, { name = "other.arcforge.au", comment = null, comment_modified_on = null, content = null, created_on = null, data = null, id = null, meta = null, modified_on = null, priority = null, private_routing = null, proxiable = null, proxied = null, settings = null, tags = null, tags_modified_on = null, ttl = null, type = null }] }
  }

  expect_failures = [cloudflare_zero_trust_tunnel_cloudflared_config.gandalf]
}
