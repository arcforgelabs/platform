# A remotely managed tunnel. Cloudflare holds the ingress rules; the host
# only gets the token (the Ansible role writes it to /etc/cloudflared/token).

resource "cloudflare_zero_trust_tunnel_cloudflared" "gateway" {
  account_id = var.account_id
  name       = var.tunnel_name
  config_src = "cloudflare"

  # Set by the caller (customer Gateways): the token is then
  # built in code, so a read-only plan key never reads it from the API.
  tunnel_secret = var.tunnel_secret
}

resource "cloudflare_zero_trust_tunnel_cloudflared_config" "gateway" {
  account_id = var.account_id
  tunnel_id  = cloudflare_zero_trust_tunnel_cloudflared.gateway.id

  config = {
    ingress = [for rule in concat([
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
      ], var.voice_hostname == "" ? [] : [
      {
        # Twilio's signed webhooks and the media stream WebSocket, to the
        # voice-call plugin on loopback. Any other path falls to the 404 rule.
        hostname = var.voice_hostname
        path     = "^/voice/"
        service  = "http://localhost:3334"
      },
      # Signed supplier webhooks, to each plugin's route on the Gateway: one
      # exact path for each supplier in hook_routes. The hooks host itself
      # has no other rule, so with no supplier every request to it falls to
      # the 404 rule and never reaches a service on the box.
      ], [for supplier in var.hook_routes : {
        hostname = var.hooks_hostname
        path     = "^/${supplier}/webhook$"
        service  = "http://localhost:18789"
      }], var.ssh_hostname == "" ? [] : [
      {
        # sshd on the host. Access (the SSH app) admits the request first.
        hostname = var.ssh_hostname
        service  = "ssh://localhost:2222"
      },
      ], [
      {
        service = "http_status:404"
      },
    ]) : rule if var.name != "cw42km" || var.reef_service_tunnel == null || contains(["ssh://localhost:2222", "http_status:404"], rule.service)]
  }

  # The SSH address is protected before it routes.
  depends_on = [cloudflare_zero_trust_access_application.ssh]
}

# The token the connector runs with. It is in the encrypted state only, and
# leaves it through the sensitive host_secrets output (outputs.tf).
# Read from the API only when the caller does not set token_from_secret: that read
# needs a write-level key, so a read-only plan gets 401.
data "cloudflare_zero_trust_tunnel_cloudflared_token" "gateway" {
  count = var.token_from_secret ? 0 : 1

  account_id = var.account_id
  tunnel_id  = cloudflare_zero_trust_tunnel_cloudflared.gateway.id
}

locals {
  # Cloudflare's token format: base64 of {"a": account, "t": tunnel id,
  # "s": the base64 tunnel secret}.
  tunnel_token = !var.token_from_secret ? one(data.cloudflare_zero_trust_tunnel_cloudflared_token.gateway[*].token) : base64encode(jsonencode({
    a = var.account_id
    t = cloudflare_zero_trust_tunnel_cloudflared.gateway.id
    s = var.tunnel_secret
  }))
}
