# Both records wait for the tunnel's ingress rules, which wait for the Access
# app: no address resolves before it is protected.
variable "reef_service_tunnel" {
  type    = string
  default = null
}

resource "cloudflare_dns_record" "gateway" {
  for_each = toset(compact([var.hostname, var.widget_hostname, var.ssh_hostname, var.voice_hostname, var.hooks_hostname]))

  zone_id = var.zone_id
  name    = each.key
  type    = "CNAME"
  content = format("%s.cfargotunnel.com",
    var.name == "cw42km" && var.reef_service_tunnel != null && each.key != var.ssh_hostname ?
    var.reef_service_tunnel : cloudflare_zero_trust_tunnel_cloudflared.gateway.id
  )
  proxied = true
  ttl     = 1
  comment = var.dns_comment

  depends_on = [cloudflare_zero_trust_tunnel_cloudflared_config.gateway]
}
