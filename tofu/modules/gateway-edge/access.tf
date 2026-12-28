locals {
  # Legacy YAML grant output only. Console/Keycloak grants are enforced on
  # the host; this value is not their effective access status.
  support_open = var.support_until == "always" || (var.support_until != null && try(timecmp(var.support_until, plantimestamp()) > 0, false))

  # One rule per address, or one for the domain.
  staff_emails_include = concat(
    var.staff_email_domain == "" ? [] : [{ email_domain = { domain = var.staff_email_domain } }],
    [for e in var.staff_emails : { email = { email = e } }],
  )

  # Or one claim rule for an Arc Forge sign-in account: the same for all its
  # boxes, never one per person. Who may use a given box is OpenClaw's
  # allowUsers on that box (design review, Part 3, Two gates).
  staff_include = var.account_claim == "" ? local.staff_emails_include : [{
    oidc = {
      claim_name           = "organization"
      claim_value          = var.account_claim
      identity_provider_id = var.identity_provider_id
    }
  }]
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
    precondition {
      condition     = var.account_claim == "" || length(local.staff_emails_include) == 0
      error_message = "An account claim admits the account's members. Do not add staff addresses to it."
    }
  }
}

# Reusable policies: staff and the default support policy refer to groups.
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
  # Reef's current group policy predates the named rehearsal sign-in.
  # Keep the group-only shape without marking the group as a secret email.
  # Select an object member. A conditional over the two values combines
  # their sensitivity marks even when the email branch is not selected.
  include = {
    original = [{ group = { id = var.support_group_id } }]
    standard = concat(
      var.ssh_support_email == null ? [{ group = { id = var.support_group_id } }] : [],
      [for email in var.ssh_support_email[*] : { email = { email = email } }],
    )
  }[var.name == "cw42km" && !var.ssh_named_support && nonsensitive(var.ssh_support_email == null) ? "original" : "standard"]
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
  # A computer enrolled in WARP with the person's own login passes Access as
  # that person, so the OpenClaw desktop apps can reach the box (they have no
  # Access sign-in). The policies below still decide (tofu/keycloak warp.tf).
  allow_authenticate_via_warp = var.allow_warp

  # Support on the UI only for internal hosts. On a customer Gateway support
  # works over SSH, which the host itself closes at the grant's end
  # (openclaw-gateway support-ssh.yml); an Access policy only
  # closes at the next apply.
  policies = concat(
    [{ id = cloudflare_zero_trust_access_policy.staff.id, precedence = 1 }],
    var.support_until == "always" ? [{ id = cloudflare_zero_trust_access_policy.support.id, precedence = 2 }] : [],
  )
}

resource "cloudflare_zero_trust_access_policy" "ssh_support" {
  count = var.ssh_group_support && var.ssh_support_group != null ? 1 : 0

  account_id       = var.account_id
  name             = "${var.name} staff SSH support"
  decision         = "allow"
  session_duration = "15m"
  include          = [{ group = { id = var.ssh_support_group.id } }]
}

# SSH through the tunnel: the gateway's build runs with the
# shared service token. Support-group people can obtain a short-lived
# certificate, but the host accepts it only while its grant is open.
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

  # The same single login method as the UI app. The build service token does
  # not use it; a support person must sign in with it.
  allowed_idps         = [var.identity_provider_id]
  app_launcher_visible = false
  session_duration     = "1h"

  policies = concat(
    [{ id = cloudflare_zero_trust_access_policy.build[0].id, precedence = 1 }],
    # Reveal only whether a sign-in was configured, never its address.
    !var.ssh_group_support && (!var.ssh_named_support || nonsensitive(var.ssh_support_email != null)) ? [{ id = cloudflare_zero_trust_access_policy.support.id, precedence = 2 }] : [],
    [for policy in cloudflare_zero_trust_access_policy.ssh_support : { id = policy.id, precedence = 2 }],
  )
}

# Access signs a short-lived SSH certificate for each support session. sshd
# trusts this CA (openclaw-gateway role, sshd drop-in); no long-lived staff
# key is ever on the host.
resource "cloudflare_zero_trust_access_short_lived_certificate" "ssh" {
  count = var.ssh_hostname == "" ? 0 : 1

  account_id = var.account_id
  app_id     = cloudflare_zero_trust_access_application.ssh[0].id
}
