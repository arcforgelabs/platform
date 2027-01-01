# Transport only. The local supervisor still requires a fresh Staff job.
# Keep null until the private identity, device posture, host and cutoff are verified.
variable "stage_operator" {
  type = object({
    email     = string
    staff_idp = string
    posture   = string
  })
  default = null
  validation {
    condition = var.stage_operator == null ? true : try(
      can(regex("^[a-z0-9][a-z0-9._+-]{0,63}@arcforge[.]au$", var.stage_operator.email)) &&
      var.stage_operator.staff_idp != var.stage_operator.posture &&
      alltrue([for id in [var.stage_operator.staff_idp, var.stage_operator.posture] :
        can(regex("^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$", id)) &&
        id != "00000000-0000-0000-0000-000000000000"
    ]), false)
    error_message = "Use one verified Staff address and distinct Staff and device checks."
  }
}

locals {
  stage_operator_targets = var.stage_operator == null ? {} : local.staff_stage
}

resource "cloudflare_zero_trust_access_policy" "stage_operator" {
  for_each         = local.stage_operator_targets
  account_id       = var.account_id
  name             = "${each.key} attended Staff SSH"
  decision         = "allow"
  session_duration = "15m"
  include          = [{ email = { email = var.stage_operator.email } }]
  require = [
    { login_method = { id = var.stage_operator.staff_idp } },
    { device_posture = { integration_uid = var.stage_operator.posture } },
    { auth_method = { auth_method = "hwk" } }
  ]
  lifecycle {
    precondition {
      condition = (
        terraform.workspace == "box-${each.key}" && length(local.staff_stage) == 1 &&
        var.zone_name == "arcforge.space" && var.team_name == "arcforgelabs" &&
        var.stage_browser != null && length(data.cloudflare_zero_trust_access_application.stage_browser) == 1 &&
        try(var.stage_browser.oidc_id != var.stage_operator.staff_idp, false) &&
        try(one([for provider in data.cloudflare_zero_trust_access_identity_providers.all.result :
          provider.id if provider.name == "Arc Forge step-up" && provider.type == "oidc"
        ]) == var.stage_operator.staff_idp, false)
      )
      error_message = "Require the pilot box, existing browser application and a distinct verified step-up provider."
    }
  }
}

resource "cloudflare_zero_trust_access_application" "stage_operator" {
  for_each                    = local.stage_operator_targets
  account_id                  = var.account_id
  name                        = "${each.key} personal Staff terminal"
  type                        = "self_hosted"
  domain                      = "${each.key}-01-support.${var.zone_name}"
  destinations                = [{ type = "public", uri = "${each.key}-01-support.${var.zone_name}" }]
  app_launcher_visible        = false
  allow_authenticate_via_warp = false
  allowed_idps                = [var.stage_operator.staff_idp]
  session_duration            = "15m"
  policies                    = [{ id = cloudflare_zero_trust_access_policy.stage_operator[each.key].id, precedence = 1 }]
}

resource "cloudflare_dns_record" "stage_operator" {
  for_each   = local.stage_operator_targets
  zone_id    = data.cloudflare_zone.space.zone_id
  name       = "${each.key}-01-support.${var.zone_name}"
  type       = "CNAME"
  content    = "${cloudflare_zero_trust_tunnel_cloudflared.staff_stage[each.key].id}.cfargotunnel.com"
  proxied    = true
  ttl        = 1
  depends_on = [cloudflare_zero_trust_tunnel_cloudflared_config.staff_stage]
}
