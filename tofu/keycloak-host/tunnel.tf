# A remotely managed tunnel. Cloudflare holds the ingress rules; the host
# only gets the token (ansible/roles/keycloak writes it to
# /etc/cloudflared/token).

data "cloudflare_zone" "site" {
  filter = {
    name = var.zone_name
  }
}

resource "cloudflare_zero_trust_tunnel_cloudflared" "keycloak" {
  account_id = var.account_id
  name       = var.label
  config_src = "cloudflare"
}

locals {
  # Keycloak's own advice for a reverse proxy: expose only /realms/ and
  # /resources/. Narrower here: only the customer realm, so the master
  # (admin) realm, the admin console (/admin/), metrics and health stay on
  # the tailnet (keycloak.org, Configuring a reverse proxy, Exposed path
  # recommendations).
  public_paths = ["^/realms/arcforge/", "^/resources/"]
}

resource "cloudflare_zero_trust_tunnel_cloudflared_config" "keycloak" {
  account_id = var.account_id
  tunnel_id  = cloudflare_zero_trust_tunnel_cloudflared.keycloak.id

  config = {
    ingress = concat(
      [for p in local.public_paths : {
        hostname = var.hostname
        path     = p
        service  = "http://localhost:8080"
      }],
      # The console's narrow admin API route (admin-api.tf). cloudflared
      # itself refuses a request without a valid Access token for that app.
      [for p in local.admin_api_paths : {
        hostname = var.admin_api_hostname
        path     = p
        service  = "http://localhost:8080"
        origin_request = {
          access = {
            required  = true
            team_name = var.team_name
            aud_tag   = [cloudflare_zero_trust_access_application.admin_api[0].aud]
          }
        }
      } if local.admin_api == 1],
      [
        # Everything else, the admin paths included, gets a 404 at the edge.
        { service = "http_status:404" },
      ],
    )
  }
}

# Waits for the ingress rules: the address never resolves to an open admin
# console.
resource "cloudflare_dns_record" "accounts" {
  zone_id = data.cloudflare_zone.site.zone_id
  name    = var.hostname
  type    = "CNAME"
  content = "${cloudflare_zero_trust_tunnel_cloudflared.keycloak.id}.cfargotunnel.com"
  proxied = true
  ttl     = 1
  comment = "Arc Forge sign-in (Keycloak), tofu/keycloak-host"

  depends_on = [cloudflare_zero_trust_tunnel_cloudflared_config.keycloak]
}

# The token the connector runs with. It is in the encrypted state only, and
# leaves it through the sensitive host_secrets output.
data "cloudflare_zero_trust_tunnel_cloudflared_token" "keycloak" {
  account_id = var.account_id
  tunnel_id  = cloudflare_zero_trust_tunnel_cloudflared.keycloak.id
}
