# A remotely managed tunnel. Cloudflare holds the ingress rules; the host
# only gets the token (the Ansible role writes it to /etc/cloudflared/token).

resource "cloudflare_zero_trust_tunnel_cloudflared" "gateway" {
  account_id = var.account_id
  name       = "${var.name}-openclaw"
  config_src = "cloudflare"
}

resource "cloudflare_zero_trust_tunnel_cloudflared_config" "gateway" {
  account_id = var.account_id
  tunnel_id  = cloudflare_zero_trust_tunnel_cloudflared.gateway.id

  config = {
    ingress = [
      {
        # cloudflared itself rejects a request without a valid Access token
        # for this app. OpenClaw checks only that the headers are present.
        hostname = local.hostname
        service  = "http://localhost:18789"
        origin_request = {
          access = {
            required  = true
            team_name = var.team_name
            aud_tag   = [cloudflare_zero_trust_access_application.gateway.aud]
          }
        }
      },
      {
        # The widget sandbox serves only the empty renderer shell. Upstream:
        # keep it outside the Access app.
        hostname = local.widget_hostname
        service  = "http://localhost:18790"
      },
      {
        service = "http_status:404"
      },
    ]
  }
}

# The token the connector runs with. It is in the encrypted state only, and
# leaves it through the sensitive host_secrets output (outputs.tf).
data "cloudflare_zero_trust_tunnel_cloudflared_token" "gateway" {
  account_id = var.account_id
  tunnel_id  = cloudflare_zero_trust_tunnel_cloudflared.gateway.id
}
