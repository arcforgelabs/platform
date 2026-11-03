# Cloudflare Access for <client id>.arcforge.space. The app exists before the
# tunnel route and both DNS records (tunnel.tf, dns.tf), so the address is
# never open, not even for a minute.

locals {
  # <env>-<role>-<client id>-<instance> (platform#514). gw = OpenClaw Gateway.
  host            = "prod-gw-${var.client_id}-${var.instance}"
  hostname        = "${var.client_id}.${var.zone_name}"
  widget_hostname = "${var.client_id}-widgets.${var.zone_name}"

  # One rule per address, or one for the domain.
  staff_include = concat(
    var.staff_email_domain == "" ? [] : [{ email_domain = { domain = var.staff_email_domain } }],
    [for e in var.staff_emails : { email = { email = e } }],
  )
}

resource "cloudflare_zero_trust_access_group" "staff" {
  account_id = var.account_id
  name       = "${var.client_id} staff"
  include    = local.staff_include

  lifecycle {
    precondition {
      condition     = length(local.staff_include) > 0
      error_message = "Set staff_email_domain or staff_emails: an empty group would let nobody in."
    }
  }
}

# Reusable policies: each refers to a group, never to a list of addresses.
resource "cloudflare_zero_trust_access_policy" "staff" {
  account_id       = var.account_id
  name             = "${var.client_id} staff"
  decision         = "allow"
  session_duration = "24h"
  include          = [{ group = { id = cloudflare_zero_trust_access_group.staff.id } }]
}

resource "cloudflare_zero_trust_access_policy" "support" {
  account_id       = var.account_id
  name             = "${var.client_id} Arc Forge support"
  decision         = "allow"
  session_duration = "8h"
  include          = [{ group = { id = var.support_group_id } }]
}

resource "cloudflare_zero_trust_access_application" "gateway" {
  account_id = var.account_id
  type       = "self_hosted"
  name       = "${var.client_id} OpenClaw"
  domain     = local.hostname
  destinations = [{
    type = "public"
    uri  = local.hostname
  }]

  # Only the chosen login method, and instant authentication: Access goes
  # straight to it with no chooser.
  allowed_idps              = [var.identity_provider_id]
  auto_redirect_to_identity = true

  app_launcher_visible       = false
  http_only_cookie_attribute = true
  session_duration           = "24h"

  policies = [
    { id = cloudflare_zero_trust_access_policy.staff.id, precedence = 1 },
    { id = cloudflare_zero_trust_access_policy.support.id, precedence = 2 },
  ]
}
