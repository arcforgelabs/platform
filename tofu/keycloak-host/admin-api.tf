# The console Worker's one road to the Keycloak admin API (platform#821,
# account model F1). The admin API is on the tailnet only, and a Cloudflare
# Worker cannot join the tailnet. So a second host name on the same tunnel
# carries ONE path family, the customer accounts of the arcforge realm:
#
#   console Worker -> accounts-admin.arcforge.au/admin/realms/arcforge/organizations...
#     (Access service token headers)
#   -> Access app "Keycloak accounts admin API" (service token only)
#   -> cloudflared checks the Access token -> Keycloak on loopback
#
# And one more, for the account sign-in rule (signin-rules.tf in
# tofu/keycloak): a person's realm role mappings, to give or take the two
# rule roles that the account Owner picks.
#
#   .../admin/realms/arcforge/users/<user ID>/role-mappings/realm
#   .../admin/realms/arcforge/users/<user ID>/role-mappings/realm/available
#
# Every other path on that host gets a 404 at the edge. The Worker gets its
# Keycloak token from the public issuer (accounts.arcforge.au), and Keycloak
# then allows only what console-accounts holds (tofu/keycloak accounts.tf).
# Proved on Keycloak 26.8.1 with KC_HOSTNAME and KC_HOSTNAME_ADMIN set as on
# the box: the admin API answers on a third host name with a public-issuer
# token (200 with the role, 401 with a bad token).

variable "admin_api_hostname" {
  type        = string
  description = "Host name of the narrow admin API route for the console. Empty: no route."
  default     = "accounts-admin.arcforge.au"

  validation {
    condition     = var.admin_api_hostname == "" || (endswith(var.admin_api_hostname, ".${var.zone_name}") && !startswith(var.admin_api_hostname, "http"))
    error_message = "Give a host name in the zone, with no https:// and no path."
  }
}

variable "team_name" {
  type        = string
  description = "The Zero Trust team name; cloudflared checks Access tokens for this team."
  default     = "steep-queen-0096"
}

locals {
  admin_api = var.admin_api_hostname == "" ? 0 : 1
  # Organizations of the arcforge realm, and a person's realm role
  # mappings. No other user path, no clients, roles, realm groups, events or
  # other realm. Keycloak then lets the console map only the two rule roles
  # (tofu/keycloak accounts.tf).
  admin_api_paths = [
    "^/admin/realms/arcforge/organizations(/|$)",
    "^/admin/realms/arcforge/users/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/role-mappings/realm(/available)?$",
  ]
}

# The console Worker sends this token's two headers. One year, renewed by
# the register row keycloak-admin-api-service-token.
resource "cloudflare_zero_trust_access_service_token" "console" {
  count = local.admin_api

  account_id = var.account_id
  name       = "Platform console to Keycloak accounts admin API"
  duration   = "8760h"
}

resource "cloudflare_zero_trust_access_policy" "console" {
  count = local.admin_api

  account_id = var.account_id
  name       = "Keycloak accounts admin API: console service token only"
  decision   = "non_identity"
  include    = [{ service_token = { token_id = cloudflare_zero_trust_access_service_token.console[0].id } }]
}

resource "cloudflare_zero_trust_access_application" "admin_api" {
  count = local.admin_api

  account_id = var.account_id
  type       = "self_hosted"
  name       = "Keycloak accounts admin API"
  domain     = var.admin_api_hostname
  destinations = [{
    type = "public"
    uri  = var.admin_api_hostname
  }]

  app_launcher_visible = false
  session_duration     = "1h"

  policies = [
    { id = cloudflare_zero_trust_access_policy.console[0].id, precedence = 1 },
  ]
}

resource "cloudflare_dns_record" "admin_api" {
  count = local.admin_api

  zone_id = data.cloudflare_zone.site.zone_id
  name    = var.admin_api_hostname
  type    = "CNAME"
  content = "${cloudflare_zero_trust_tunnel_cloudflared.keycloak.id}.cfargotunnel.com"
  proxied = true
  ttl     = 1
  comment = "Keycloak accounts admin API for the Platform console, tofu/keycloak-host"

  # The host resolves only once Access and the path rule are in place.
  depends_on = [cloudflare_zero_trust_tunnel_cloudflared_config.keycloak]
}

# The only way the service token secret leaves the state.
# platform-keycloak console-handoff copies it to OpenBao (Arc: 1212
# keycloak-console-handoff SHA) and platform-console account-values on to the
# console Worker secrets
# KEYCLOAK_ACCESS_CLIENT_ID and KEYCLOAK_ACCESS_CLIENT_SECRET.
output "admin_api_service_token" {
  sensitive = true
  value = local.admin_api == 0 ? null : {
    client_id     = cloudflare_zero_trust_access_service_token.console[0].client_id
    client_secret = cloudflare_zero_trust_access_service_token.console[0].client_secret
  }
}

output "admin_api_origin" {
  description = "The console's KEYCLOAK_ADMIN_ORIGIN. Not secret."
  value       = var.admin_api_hostname == "" ? "" : "https://${var.admin_api_hostname}"
}
