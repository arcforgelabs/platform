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

  # These requests come from MCP clients without an Access browser cookie.
  # Sure serves discovery and validates the OAuth grant or bearer token.
  mcp_client_paths = [
    "/.well-known/oauth-authorization-server",
    "/.well-known/oauth-protected-resource",
    "/.well-known/oauth-protected-resource/mcp",
    "/mcp",
    "/oauth/token",
    "/register",
  ]
}

resource "cloudflare_zero_trust_access_policy" "owner" {
  account_id       = var.account_id
  name             = "Sure finance: owner only"
  decision         = "allow"
  session_duration = "8h"
  include          = [{ email = { email = var.sure_owner_email } }]

  lifecycle {
    precondition {
      condition     = local.sign_in != null
      error_message = "No Access login method named \"Arc Forge sign-in\": apply tofu/keycloak first."
    }
  }
}

# The app exists before the address does, so Sure is never open.
resource "cloudflare_zero_trust_access_application" "sure" {
  account_id = var.account_id
  type       = "self_hosted"
  name       = "Sure finance"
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
    { id = cloudflare_zero_trust_access_policy.owner.id, precedence = 1 },
  ]
}

resource "cloudflare_zero_trust_access_policy" "mcp_client" {
  account_id = var.account_id
  name       = "Sure MCP: native OAuth endpoints"
  decision   = "bypass"
  include    = [{ everyone = {} }]
}

resource "cloudflare_zero_trust_access_application" "mcp_client" {
  account_id = var.account_id
  type       = "self_hosted"
  name       = "Sure MCP protocol"
  destinations = [for path in local.mcp_client_paths : {
    type = "public"
    uri  = "${var.hostname}${path}"
  }]

  app_launcher_visible = false
  policies = [
    { id = cloudflare_zero_trust_access_policy.mcp_client.id, precedence = 1 },
  ]
}

resource "cloudflare_zero_trust_access_application" "personal_mcp" {
  account_id = var.account_id
  type       = "self_hosted"
  name       = "Sure personal MCP protocol"
  destinations = [for path in local.mcp_client_paths : {
    type = "public"
    uri  = "personal-money.arcforge.au${path}"
  }]

  app_launcher_visible = false
  policies = [
    { id = cloudflare_zero_trust_access_policy.mcp_client.id, precedence = 1 },
  ]
}

# A rebuild (local.build in main.tf) makes a new join key, and with it a new
# tunnel: the old tunnel token stops working with the old box.
resource "cloudflare_zero_trust_tunnel_cloudflared" "sure" {
  account_id = var.account_id
  name       = var.label
  config_src = "cloudflare"

  lifecycle {
    replace_triggered_by = [tailscale_tailnet_key.join]
  }
}

resource "cloudflare_zero_trust_tunnel_cloudflared_config" "sure" {
  account_id = var.account_id
  tunnel_id  = cloudflare_zero_trust_tunnel_cloudflared.sure.id

  config = {
    ingress = [
      {
        hostname = var.hostname
        path     = "^(${join("|", [for path in local.mcp_client_paths : replace(path, ".", "[.]")])})$"
        service  = "http://127.0.0.1:3000"
      },
      {
        hostname = var.hostname
        service  = "http://127.0.0.1:3000"
        # The browser and all other paths still require the owner-only Access JWT.
        origin_request = {
          access = {
            required  = true
            team_name = var.team_name
            aud_tag   = [cloudflare_zero_trust_access_application.sure.aud]
          }
        }
      },
      {
        hostname = "personal-money.arcforge.au"
        path     = "^(${join("|", [for path in local.mcp_client_paths : replace(path, ".", "[.]")])})$"
        service  = "http://127.0.0.1:3001"
      },
      {
        hostname = "personal-money.arcforge.au"
        service  = "http://127.0.0.1:3001"
        # The browser and all other paths still require the owner-only Access JWT.
        origin_request = {
          access = {
            required  = true
            team_name = var.team_name
            aud_tag   = [cloudflare_zero_trust_access_application.personal.aud]
          }
        }
      },
      # Anything else gets a 404 at the edge.
      { service = "http_status:404" },
    ]
  }

  depends_on = [cloudflare_zero_trust_access_application.mcp_client, cloudflare_zero_trust_access_application.personal_mcp]
}

# Waits for the Access app and the ingress rule: the address never resolves
# to an open Sure.
resource "cloudflare_dns_record" "finance" {
  zone_id = data.cloudflare_zone.site.zone_id
  name    = var.hostname
  type    = "CNAME"
  content = "${cloudflare_zero_trust_tunnel_cloudflared.sure.id}.cfargotunnel.com"
  proxied = true
  ttl     = 1
  comment = "Sure finance, tofu/sure-host"

  depends_on = [cloudflare_zero_trust_tunnel_cloudflared_config.sure]
}

# The token the connector runs with. It is in the encrypted state and the
# instance's user data. Whoever holds it can run a second connector of this
# tunnel and see staff traffic after Access, and every Vultr key of the
# account that may view servers can read the user data (each key works only
# from the gateway's address). The same trade as ci-runner's App key.
data "cloudflare_zero_trust_tunnel_cloudflared_token" "sure" {
  account_id = var.account_id
  tunnel_id  = cloudflare_zero_trust_tunnel_cloudflared.sure.id
}

resource "cloudflare_zero_trust_access_application" "personal" {
  account_id = var.account_id
  type       = "self_hosted"
  name       = "Sure personal"
  domain     = "personal-money.arcforge.au"
  destinations = [{
    type = "public"
    uri  = "personal-money.arcforge.au"
  }]

  allowed_idps              = [local.sign_in]
  auto_redirect_to_identity = true

  app_launcher_visible       = false
  http_only_cookie_attribute = true
  session_duration           = "8h"

  policies = [
    { id = cloudflare_zero_trust_access_policy.owner.id, precedence = 1 },
  ]
}

resource "cloudflare_dns_record" "personal" {
  zone_id = data.cloudflare_zone.site.zone_id
  name    = "personal-money.arcforge.au"
  type    = "CNAME"
  content = "${cloudflare_zero_trust_tunnel_cloudflared.sure.id}.cfargotunnel.com"
  proxied = true
  ttl     = 1
  comment = "Sure personal, tofu/sure-host"

  depends_on = [cloudflare_zero_trust_tunnel_cloudflared_config.sure]
}
