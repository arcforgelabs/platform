# The Citadel staff step-up (ui/worker/staff.ts). A staff big action (make an
# account, build a box, remove a person, waive money) goes to the console
# path /api/staff/high. That path has its own Access app, more specific than
# the console app: it signs in through "Arc Forge step-up" (tofu/keycloak,
# prompt=login), so the person signs in again, and the session lasts 15
# minutes. The Worker checks this app's audience (STEP_UP_AUD) and the
# security key in amr itself.
#
# Keep the legacy /api/high destination while the full Console is behind
# Cloudflare Access. The ordinary Access app has more specific Archive paths
# for the pilot box. With console_signin on, the Worker owns customer step-up.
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
  destinations = concat(
    var.console_signin ? [] : [{ type = "public", uri = "${var.hostname}/api/high" }],
    [{ type = "public", uri = "${var.hostname}/api/staff/high" }],
  )

  allowed_idps              = [local.step_up_idp]
  auto_redirect_to_identity = true

  app_launcher_visible       = false
  http_only_cookie_attribute = true
  session_duration           = "15m"

  policies = [
    { id = cloudflare_zero_trust_access_policy.step_up[0].id, precedence = 1 },
  ]
}

# An Owner's box delete (ui/worker/routes/removals.ts). Off: the delete
# routes answer 404 and the card menu shows no Delete box. Turn it on only
# after the order runner's delete stages are live (platform#819), so an ask
# is never left with nothing to take it.
variable "box_removals" {
  type        = bool
  description = "Open the Owner's box delete (Delete box on the agent card). Needs console_signin, order_db_bound and the order runner's delete stages."
  default     = false

  validation {
    condition     = !var.box_removals || (var.console_signin && var.order_db_bound)
    error_message = "box_removals needs console_signin (the customer fresh sign-in flow) and order_db_bound."
  }
}

variable "box_archive_ids" {
  type        = set(string)
  description = "Boxes enabled for the Archive and Unarchive pilot."
  default     = []

  validation {
    condition = length(var.box_archive_ids) == 0 || (
      var.order_db_bound &&
      alltrue([for id in var.box_archive_ids : can(regex("^[bc][0-9a-hjkmnp-tv-z]{5}$", id))])
    )
    error_message = "Archive needs valid box IDs and order_db_bound."
  }
}

locals {
  step_up_bindings = concat(var.staff_step_up ? [
    { type = "plain_text", name = "STEP_UP_AUD", text = cloudflare_zero_trust_access_application.step_up[0].aud },
    ] : [], var.box_removals ? [
    { type = "plain_text", name = "BOX_REMOVALS", text = "on" },
    ] : [], length(var.box_archive_ids) > 0 ? [
    { type = "plain_text", name = "BOX_ARCHIVE_IDS", text = join(",", sort(tolist(var.box_archive_ids))) },
  ] : [])
}
