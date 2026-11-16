# Edge rules for the zone. A zone has one entry-point ruleset per phase, so
# this stack owns every custom rule and every rate-limit rule in arcforge.au.
# Add a rule for another host here, never in a second stack or by hand
# (README.md, One owner per phase).

data "cloudflare_zone" "site" {
  filter = {
    name = var.zone_name
  }
}

locals {
  accounts = "http.host eq \"${var.accounts_hostname}\""

  # Keycloak's browser sign-in form posts to login-actions; apps and agents
  # get tokens from the token endpoint. Both are the targets of password
  # guessing. The Free plan allows only the path in a rate-limit expression,
  # and no other host in the zone serves /realms/.
  login_paths = join(" or ", [
    "http.request.uri.path wildcard r\"/realms/*/login-actions/*\"",
    "http.request.uri.path wildcard r\"/realms/*/protocol/openid-connect/token\"",
  ])

  # Keycloak's sign-up form (login-actions/registration) and the direct link
  # to it (openid-connect/registrations). Every method: a browser that passed
  # the challenge on the form keeps the clearance cookie for its post, and a
  # bot that posts straight to the form gets the challenge.
  registration_paths = join(" or ", [
    "http.request.uri.path wildcard r\"/realms/*/login-actions/registration\"",
    "http.request.uri.path wildcard r\"/realms/*/protocol/openid-connect/registrations\"",
  ])
}

resource "cloudflare_ruleset" "custom" {
  zone_id     = data.cloudflare_zone.site.zone_id
  name        = "Arc Forge edge rules"
  description = "Custom rules for ${var.zone_name}, from tofu/edge-rules."
  kind        = "zone"
  phase       = "http_request_firewall_custom"

  rules = [
    {
      # The master realm signs in Keycloak administrators. Its sign-in uses the
      # admin host on the tailnet (tailscale serve), so it never needs the
      # public address. The tunnel already drops /admin/.
      ref         = "accounts_block_master_realm"
      description = "accounts: block the master (admin) realm in public"
      expression  = "${local.accounts} and starts_with(http.request.uri.path, \"/realms/master\")"
      action      = "block"
      enabled     = true
    },
    {
      # Keycloak's public pages and OpenID endpoints need only these methods.
      ref         = "accounts_block_odd_methods"
      description = "accounts: allow only GET, HEAD, POST and OPTIONS"
      expression  = "${local.accounts} and not http.request.method in {\"GET\" \"HEAD\" \"POST\" \"OPTIONS\"}"
      action      = "block"
      enabled     = true
    },
    {
      # Self sign-up (tofu/keycloak self_registration_enabled). Cloudflare's
      # own challenge, not Keycloak's reCAPTCHA (Google, a new supplier). Apply
      # this before sign-up is turned on.
      ref         = "accounts_challenge_sign_up"
      description = "accounts: managed challenge on the sign-up pages"
      expression  = "${local.accounts} and (${local.registration_paths})"
      action      = "managed_challenge"
      enabled     = true
    },
  ]
}

resource "cloudflare_ruleset" "rate_limit" {
  zone_id     = data.cloudflare_zone.site.zone_id
  name        = "Arc Forge rate limits"
  description = "Rate-limit rules for ${var.zone_name}, from tofu/edge-rules."
  kind        = "zone"
  phase       = "http_ratelimit"

  rules = [
    {
      ref         = "accounts_login_rate"
      description = "accounts: limit sign-in and token requests per IP"
      expression  = "(${local.login_paths}) and http.request.method eq \"POST\""
      action      = "block"
      enabled     = true
      ratelimit = {
        # The Free plan counts by IP within each Cloudflare data centre.
        characteristics     = ["cf.colo.id", "ip.src"]
        period              = var.login_rate_limit.period
        requests_per_period = var.login_rate_limit.requests_per_period
        mitigation_timeout  = var.login_rate_limit.mitigation_timeout
      }
    },
  ]
}

# A person who opens the sign-in host itself, or finishes "Forgot password?"
# with no app to go back to, lands on Keycloak's account page. Send the bare
# host and the account page's front door to the console; the console's own
# sign-in brings them back signed in. Deeper account pages (passkeys,
# password) still work (Samuel, 16 Nov 2026).
resource "cloudflare_ruleset" "redirect" {
  zone_id     = data.cloudflare_zone.site.zone_id
  name        = "Arc Forge redirects"
  description = "Single redirects for ${var.zone_name}, from tofu/edge-rules."
  kind        = "zone"
  phase       = "http_request_dynamic_redirect"

  rules = [
    {
      ref         = "accounts_front_door_to_console"
      description = "accounts: the bare host and the account page front door go to the console"
      expression  = "${local.accounts} and http.request.uri.path in {\"/\" \"/realms/arcforge\" \"/realms/arcforge/\" \"/realms/arcforge/account\" \"/realms/arcforge/account/\"}"
      action      = "redirect"
      enabled     = true
      action_parameters = {
        from_value = {
          status_code           = 302
          preserve_query_string = false
          target_url = {
            value = "https://${var.console_hostname}/"
          }
        }
      }
    },
  ]
}
