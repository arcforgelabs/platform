# A remotely managed tunnel. Cloudflare holds the ingress rules; the host
# only gets the token (the Ansible role writes it to /etc/cloudflared/token).

resource "cloudflare_zero_trust_tunnel_cloudflared" "gateway" {
  account_id = var.account_id
  name       = var.tunnel_name
  config_src = "cloudflare"
}

resource "cloudflare_zero_trust_tunnel_cloudflared_config" "gateway" {
  account_id = var.account_id
  tunnel_id  = cloudflare_zero_trust_tunnel_cloudflared.gateway.id

  config = {
    ingress = concat([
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
      ], var.ssh_hostname == "" ? [] : [
      {
        # sshd on the host. Access (the SSH app) admits the request first.
        hostname = var.ssh_hostname
        service  = "ssh://localhost:2222"
      },
      ], [
      {
        service = "http_status:404"
      },
    ])
  }

  # The SSH address is protected before it routes.
  depends_on = [cloudflare_zero_trust_access_application.ssh]
}

# The token the connector runs with. It is in the encrypted state only, and
# leaves it through the sensitive host_secrets output (outputs.tf).
data "cloudflare_zero_trust_tunnel_cloudflared_token" "gateway" {
  account_id = var.account_id
  tunnel_id  = cloudflare_zero_trust_tunnel_cloudflared.gateway.id
}
