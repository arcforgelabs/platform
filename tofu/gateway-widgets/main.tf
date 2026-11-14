# Interim DNS for hand-built Gateways (platform#1164). The existing tunnel,
# chat record and Access application stay outside this stack. Remove each
# widget record only after its replacement passes the rebuild gate (#117).
variable "state_passphrase" {
  type      = string
  sensitive = true

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must have at least 32 characters."
  }
}

data "cloudflare_zone" "site" {
  filter = { name = "arcforge.au" }
}

# Install and verify the three local ingress rules before this apply. A
# DNS record made while --url still catches every name would expose chat.
resource "cloudflare_dns_record" "gandalf_widgets" {
  zone_id = data.cloudflare_zone.site.zone_id
  name    = "gandalf-widgets.arcforge.au"
  type    = "CNAME"
  content = "6597e99e-3abb-4856-a430-f5b984eabc82.cfargotunnel.com"
  proxied = true
  ttl     = 1
  comment = "Gandalf widget sandbox only; platform#1164"
}
