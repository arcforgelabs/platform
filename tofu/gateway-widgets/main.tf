# Interim edge for hand-built Gateways (platform#1164): the bridge Samuel chose
# on 15 Nov 2026. Gandalf's existing tunnel gets its rules from code, the
# gateway-edge way, instead of from a file on the box. The tunnel itself, the
# chat record and the Access application stay outside this stack. Remove this
# stack only after the rebuild (#117) passes its gate.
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

locals {
  account_id = "fdc03af65091401927c0557d895df743"
  tunnel_id  = "6597e99e-3abb-4856-a430-f5b984eabc82"
}

# Every record in this zone that sends traffic to Gandalf's tunnel. Today the
# box sends every name to chat; the rules below end that catch-all, so a name
# other than chat or the widget name would stop working. The plan stops then.
data "cloudflare_dns_records" "gandalf_tunnel" {
  zone_id   = data.cloudflare_zone.site.zone_id
  content   = { exact = "${local.tunnel_id}.cfargotunnel.com" }
  max_items = 50
}

# Cloudflare holds the rules (source "cloudflare"); the connector on the box
# takes them when it connects, as on code-built Gateways (tofu/modules/
# gateway-edge). Chat keeps its Access application at the edge, as today. The
# sandbox stays outside Access (upstream), on the box's port Gateway + 1.
resource "cloudflare_zero_trust_tunnel_cloudflared_config" "gandalf" {
  account_id = local.account_id
  tunnel_id  = local.tunnel_id
  source     = "cloudflare"

  config = {
    ingress = [
      {
        hostname = "gandalf.arcforge.au"
        service  = "http://127.0.0.1:19189"
      },
      {
        hostname = "gandalf-widgets.arcforge.au"
        service  = "http://127.0.0.1:19190"
      },
      {
        service = "http_status:404"
      },
    ]
  }

  lifecycle {
    precondition {
      condition = alltrue([
        for record in data.cloudflare_dns_records.gandalf_tunnel.result :
        contains(["gandalf.arcforge.au", "gandalf-widgets.arcforge.au"], record.name)
      ])
      error_message = "Another name points to Gandalf's tunnel; the new rules would cut it off."
    }
  }
}

# Made after the rules: a widget name made while the box still catches every
# name would reach chat.
resource "cloudflare_dns_record" "gandalf_widgets" {
  depends_on = [cloudflare_zero_trust_tunnel_cloudflared_config.gandalf]

  zone_id = data.cloudflare_zone.site.zone_id
  name    = "gandalf-widgets.arcforge.au"
  type    = "CNAME"
  content = "${local.tunnel_id}.cfargotunnel.com"
  proxied = true
  ttl     = 1
  comment = "Gandalf widget sandbox only; platform#1164"
}
