# The Citadel staff step-up (ui/worker/staff.ts). A staff big action (make an
# account, build a box, remove a person, waive money) goes to the console
# path /api/staff/high. That path has its own Access app, more specific than
# the console app: it signs in through "Arc Forge step-up" (tofu/keycloak,
# prompt=login), so the person signs in again, and the session lasts 15
# minutes. The Worker checks this app's audience (STEP_UP_AUD) and the
# security key in amr itself.
#
# Off: no app, no STEP_UP_AUD, and every staff big action answers 404.

variable "staff_step_up" {
  type        = bool
  description = "Make the staff step-up Access app on /api/staff/high and give the Worker its audience."
  default     = true
}

locals {
  step_up     = var.staff_step_up ? 1 : 0
  step_up_idp = one([for p in data.cloudflare_zero_trust_access_identity_providers.all.result : p.id if p.type == "oidc" && p.name == "Arc Forge step-up"])
}

resource "cloudflare_zero_trust_access_policy" "step_up" {
  count = local.step_up

  account_id       = var.account_id
  name             = "Platform console staff step-up: a fresh Arc Forge sign-in"
  decision         = "allow"
  session_duration = "15m"
  include          = [{ login_method = { id = local.step_up_idp } }]

  lifecycle {
    precondition {
      condition     = local.step_up_idp != null
      error_message = "No Access login method named \"Arc Forge step-up\": apply tofu/keycloak first, or set staff_step_up = false."
    }
  }
}

resource "cloudflare_zero_trust_access_application" "step_up" {
  count = local.step_up

  account_id = var.account_id
  type       = "self_hosted"
  name       = "Platform console staff step-up"
  domain     = "${var.hostname}/api/staff/high"
  destinations = [{
    type = "public"
    uri  = "${var.hostname}/api/staff/high"
  }]

  allowed_idps              = [local.step_up_idp]
  auto_redirect_to_identity = true

  app_launcher_visible       = false
  http_only_cookie_attribute = true
  session_duration           = "15m"

  policies = [
    { id = cloudflare_zero_trust_access_policy.step_up[0].id, precedence = 1 },
  ]
}

locals {
  step_up_bindings = var.staff_step_up ? [
    { type = "plain_text", name = "STEP_UP_AUD", text = cloudflare_zero_trust_access_application.step_up[0].aud },
  ] : []
}
