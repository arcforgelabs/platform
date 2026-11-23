# The way in for staff: one Access app on the whole host name, and a
# remotely managed tunnel. Cloudflare holds the ingress rule; the host gets
# only the tunnel token, in its first-boot user data (the state is
# encrypted, and a container on the box cannot read the metadata service).
#
# The public chat widget paths (/widget, /packs, /cable, /api/v1/widget)
# are not open yet: Citadel step 6 adds them with the console chat panel.
# Until then every path needs a staff sign-in.

data "cloudflare_zone" "site" {
  filter = {
    name = var.zone_name
  }
}

# Made by tofu/keycloak. The plan fails here until that stack is applied.
data "cloudflare_zero_trust_access_identity_providers" "all" {
  account_id = var.account_id
}

locals {
  sign_in = one([for p in data.cloudflare_zero_trust_access_identity_providers.all.result : p.id if p.type == "oidc" && p.name == "Arc Forge sign-in"])
}

# Members of the Arc Forge account: its Owners (staff admins) and the
# staff/support group (Support), as the console's Citadel staff check. A
# customer is never a member of that account. Chatwoot then asks for its own
# agent sign-in.
resource "cloudflare_zero_trust_access_policy" "staff" {
  account_id       = var.account_id
  name             = "Chatwoot support desk: members of the Arc Forge account"
  decision         = "allow"
  session_duration = "8h"
  include = [{
    oidc = {
      claim_name           = "organization"
      claim_value          = var.staff_account
      identity_provider_id = local.sign_in
    }
  }]

  lifecycle {
    precondition {
      condition     = local.sign_in != null
      error_message = "No Access login method named \"Arc Forge sign-in\": apply tofu/keycloak first."
    }
  }
}

# The app exists before the address does, so Chatwoot is never open.
resource "cloudflare_zero_trust_access_application" "chatwoot" {
  account_id = var.account_id
  type       = "self_hosted"
  name       = "Chatwoot support desk"
  domain     = var.hostname
  destinations = [{
    type = "public"
    uri  = var.hostname
  }]

  allowed_idps              = [local.sign_in]
  auto_redirect_to_identity = true

  app_launcher_visible       = false
  http_only_cookie_attribute = true
  session_duration           = "8h"

  policies = [
    { id = cloudflare_zero_trust_access_policy.staff.id, precedence = 1 },
  ]
}

resource "cloudflare_zero_trust_tunnel_cloudflared" "chatwoot" {
  account_id = var.account_id
  name       = var.label
  config_src = "cloudflare"
}

resource "cloudflare_zero_trust_tunnel_cloudflared_config" "chatwoot" {
  account_id = var.account_id
  tunnel_id  = cloudflare_zero_trust_tunnel_cloudflared.chatwoot.id

  config = {
    ingress = [
      {
        hostname = var.hostname
        service  = "http://localhost:3000"
        # cloudflared itself refuses a request without a valid Access token
        # for this app, so the tunnel is no way around Access.
        origin_request = {
          access = {
            required  = true
            team_name = var.team_name
            aud_tag   = [cloudflare_zero_trust_access_application.chatwoot.aud]
          }
        }
      },
      # Anything else gets a 404 at the edge.
      { service = "http_status:404" },
    ]
  }
}

# Waits for the Access app and the ingress rule: the address never resolves
# to an open Chatwoot.
resource "cloudflare_dns_record" "support" {
  zone_id = data.cloudflare_zone.site.zone_id
  name    = var.hostname
  type    = "CNAME"
  content = "${cloudflare_zero_trust_tunnel_cloudflared.chatwoot.id}.cfargotunnel.com"
  proxied = true
  ttl     = 1
  comment = "Chatwoot support desk, tofu/chatwoot-host"

  depends_on = [cloudflare_zero_trust_tunnel_cloudflared_config.chatwoot]
}

# The token the connector runs with. It is in the encrypted state and the
# instance's user data only.
data "cloudflare_zero_trust_tunnel_cloudflared_token" "chatwoot" {
  account_id = var.account_id
  tunnel_id  = cloudflare_zero_trust_tunnel_cloudflared.chatwoot.id
}
