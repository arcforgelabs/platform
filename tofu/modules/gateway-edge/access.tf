locals {
  # One rule per address, or one for the domain.
  staff_include = concat(
    var.staff_email_domain == "" ? [] : [{ email_domain = { domain = var.staff_email_domain } }],
    [for e in var.staff_emails : { email = { email = e } }],
  )
}

resource "cloudflare_zero_trust_access_group" "staff" {
  account_id = var.account_id
  name       = "${var.name} staff"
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
  name             = "${var.name} staff"
  decision         = "allow"
  session_duration = "24h"
  include          = [{ group = { id = cloudflare_zero_trust_access_group.staff.id } }]
}

resource "cloudflare_zero_trust_access_policy" "support" {
  account_id       = var.account_id
  name             = "${var.name} Arc Forge support"
  decision         = "allow"
  session_duration = "8h"
  include          = [{ group = { id = var.support_group_id } }]
}

resource "cloudflare_zero_trust_access_application" "gateway" {
  account_id = var.account_id
  type       = "self_hosted"
  name       = "${var.name} OpenClaw"
  domain     = var.hostname
  destinations = [{
    type = "public"
    uri  = var.hostname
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

# SSH through the tunnel (platform#986): the gateway's build runs only, with
# the shared service token. No person gets in by this route yet; support
# access comes from a grant that the customer makes (platform#986 design).
resource "cloudflare_zero_trust_access_policy" "build" {
  count = var.ssh_hostname == "" ? 0 : 1

  account_id       = var.account_id
  name             = "${var.name} gateway build"
  decision         = "non_identity"
  session_duration = "1h"
  include          = [{ service_token = { token_id = var.build_service_token_id } }]

  lifecycle {
    precondition {
      condition     = var.build_service_token_id != ""
      error_message = "An SSH route needs build_service_token_id."
    }
  }
}

resource "cloudflare_zero_trust_access_application" "ssh" {
  count = var.ssh_hostname == "" ? 0 : 1

  account_id = var.account_id
  type       = "self_hosted"
  name       = "${var.name} SSH"
  domain     = var.ssh_hostname
  destinations = [{
    type = "public"
    uri  = var.ssh_hostname
  }]

  app_launcher_visible = false
  session_duration     = "1h"

  policies = [
    { id = cloudflare_zero_trust_access_policy.build[0].id, precedence = 1 },
  ]
}
