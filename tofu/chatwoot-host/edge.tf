# The way in for staff: one Access app on the whole host name, and a
# remotely managed tunnel. Cloudflare holds the ingress rule; the host gets
# only the tunnel token, in its first-boot user data (the state is
# encrypted, and a container on the box cannot read the metadata service).
#
# The chat widget's paths are public (Citadel step 6, the console chat
# panel): a customer's browser loads the widget from here with no Arc Forge
# staff sign-in. They are the exact paths the widget asked for on a real
# Chatwoot 4.20.1 (README, Chat widget), and nothing else:
#   /packs/js/sdk.js   the loader the console page runs
#   /widget            the widget's own page, in a frame
#   /vite/assets/*     its scripts and styles (built files, no data)
#   /brand-assets/*    its logo
#   /api/v1/widget/*   its API: the inbox's website token and the contact's
#                      own token; Chatwoot takes a person ID only with the
#                      console's hash (identity validation on)
#   /cable             Chatwoot's live updates: each stream needs its token
# Every other path, the agent app and its API among them, keeps the staff
# app and the tunnel's Access check.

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

locals {
  widget_paths = ["packs/js/sdk.js", "widget", "vite/assets", "brand-assets", "api/v1/widget", "cable"]
  # The tunnel's rule for the same paths, as one regular expression on the
  # path (cloudflared matches the path only, not the query).
  widget_path_re = "^/(packs/js/sdk\\.js|widget|vite/assets/[A-Za-z0-9._-]+|brand-assets/[A-Za-z0-9._-]+|api/v1/widget/[A-Za-z0-9/_-]+|cable)$"
}

resource "cloudflare_zero_trust_access_policy" "widget_public" {
  account_id = var.account_id
  name       = "Chatwoot chat widget: public, guarded by Chatwoot"
  decision   = "bypass"
  include    = [{ everyone = {} }]
}

# More specific than the staff app, so Access lets these paths through.
resource "cloudflare_zero_trust_access_application" "widget" {
  account_id = var.account_id
  type       = "self_hosted"
  name       = "Chatwoot chat widget (public)"
  domain     = "${var.hostname}/widget"
  destinations = [for p in local.widget_paths : {
    type = "public"
    uri  = "${var.hostname}/${p}"
  }]

  app_launcher_visible = false

  policies = [
    { id = cloudflare_zero_trust_access_policy.widget_public.id, precedence = 1 },
  ]
}

# A rebuild (local.build in main.tf) makes a new join key, and with it a new
# tunnel: the old tunnel token stops working with the old box.
resource "cloudflare_zero_trust_tunnel_cloudflared" "chatwoot" {
  account_id = var.account_id
  name       = var.label
  config_src = "cloudflare"

  lifecycle {
    replace_triggered_by = [tailscale_tailnet_key.join]
  }
}

resource "cloudflare_zero_trust_tunnel_cloudflared_config" "chatwoot" {
  account_id = var.account_id
  tunnel_id  = cloudflare_zero_trust_tunnel_cloudflared.chatwoot.id

  config = {
    ingress = [
      # The widget's paths: no Access token, since a customer has none.
      {
        hostname = var.hostname
        path     = local.widget_path_re
        service  = "http://127.0.0.1:3000"
      },
      {
        hostname = var.hostname
        service  = "http://127.0.0.1:3000"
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
# instance's user data. Whoever holds it can run a second connector of this
# tunnel and see staff traffic after Access, and every Vultr key of the
# account that may view servers can read the user data (each key works only
# from the gateway's address). The same trade as ci-runner's App key.
data "cloudflare_zero_trust_tunnel_cloudflared_token" "chatwoot" {
  account_id = var.account_id
  tunnel_id  = cloudflare_zero_trust_tunnel_cloudflared.chatwoot.id
}
