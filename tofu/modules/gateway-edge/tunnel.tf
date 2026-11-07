# A remotely managed tunnel. Cloudflare holds the ingress rules; the host
# only gets the token (the Ansible role writes it to /etc/cloudflared/token).

# Opt-in at creation only. random_bytes retains 32 cryptographic bytes across
# plans/applies; the calling internal roots enforce encrypted state and plans.
resource "random_bytes" "tunnel" {
  count  = var.retain_tunnel_secret ? 1 : 0
  length = 32
}

resource "cloudflare_zero_trust_tunnel_cloudflared" "gateway" {
  account_id    = var.account_id
  name          = var.tunnel_name
  config_src    = "cloudflare"
  tunnel_secret = var.retain_tunnel_secret ? random_bytes.tunnel[0].base64 : null
}

resource "cloudflare_zero_trust_tunnel_cloudflared_config" "gateway" {
  account_id = var.account_id
  tunnel_id  = cloudflare_zero_trust_tunnel_cloudflared.gateway.id

  config = {
    ingress = [
      {
        # cloudflared itself rejects a request without a valid Access token
        # for this app. OpenClaw checks only that the headers are present.
        hostname = var.hostname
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
        hostname = var.widget_hostname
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
  count      = var.retain_tunnel_secret ? 0 : 1
  account_id = var.account_id
  tunnel_id  = cloudflare_zero_trust_tunnel_cloudflared.gateway.id
}

# Preserve the original default/customer token state, including moves from the
# customer-gateway extraction. No tunnel resource address or credential changes.
moved {
  from = data.cloudflare_zero_trust_tunnel_cloudflared_token.gateway
  to   = data.cloudflare_zero_trust_tunnel_cloudflared_token.gateway[0]
}

locals {
  # cloudflared connection.TunnelToken: s is base64 ([]byte in Go), not hex.
  tunnel_token = var.retain_tunnel_secret ? base64encode(jsonencode({
    a = var.account_id
    s = random_bytes.tunnel[0].base64
    t = cloudflare_zero_trust_tunnel_cloudflared.gateway.id
  })) : data.cloudflare_zero_trust_tunnel_cloudflared_token.gateway[0].token
}
