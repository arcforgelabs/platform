# Both records wait for the tunnel's ingress rules, which wait for the Access
# app: no address resolves before it is protected.
resource "cloudflare_dns_record" "gateway" {
  for_each = toset(compact(concat([var.hostname, var.widget_hostname, var.ssh_hostname, var.voice_hostname, var.hooks_hostname], var.address_hostnames)))

  zone_id = var.zone_id
  name    = each.key
  type    = "CNAME"
  content = "${cloudflare_zero_trust_tunnel_cloudflared.gateway.id}.cfargotunnel.com"
  proxied = true
  ttl     = 1
  comment = var.dns_comment

  depends_on = [cloudflare_zero_trust_tunnel_cloudflared_config.gateway]
}
