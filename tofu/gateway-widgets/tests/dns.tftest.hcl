mock_provider "cloudflare" {
  mock_data "cloudflare_zone" {
    defaults = { zone_id = "0123456789abcdef0123456789abcdef" }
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
