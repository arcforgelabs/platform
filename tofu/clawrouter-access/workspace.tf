# The staging status path proves the owner policy before Console attachment.
variable "prepare_workspace_console" {
  type    = bool
  default = false
}

locals {
  workspace_console_idp = "378de144-7939-45fd-a9a7-027d372644e8"
}

resource "cloudflare_zero_trust_access_policy" "workspace_console" {
  count            = var.prepare_workspace_console ? 1 : 0
  account_id       = var.account_id
  name             = "ClawRouter - Samuel via Workspace"
  decision         = "allow"
  session_duration = "15m"
  mfa_config = {
    allowed_authenticators = ["security_key"]
    mfa_disabled           = false
    session_duration       = "0m"
  }
  lifecycle {
    precondition {
      condition = (
        local.staff_console && local.staff_provider_matches && local.staff_email_matches &&
        local.workspace_console_idp != var.clawrouter_staff_idp &&
        var.hostname == "clawrouter.arcforge.au"
      )
      error_message = "Keep the reviewed Staff route and exact Console owner."
    }
  }
  include = [{ email = { email = var.samuel_email } }]
  require = [
    # Existing organisation Gateway check, not consumer WARP.
    { device_posture = { integration_uid = "fd8aec6a-85c7-4729-9e64-507807710709" } },
    { login_method = { id = local.workspace_console_idp } },
    { saml = {
      identity_provider_id = local.workspace_console_idp
      attribute_name       = "staff_username"
      attribute_value      = local.staff_username
    } }
  ]
}

variable "attach_workspace_console" {
  type    = bool
  default = false
}

resource "cloudflare_zero_trust_access_application" "workspace_status" {
  count                      = var.prepare_workspace_console ? 1 : 0
  account_id                 = var.account_id
  type                       = "self_hosted"
  name                       = "ClawRouter staging - Workspace status"
  domain                     = "clawrouter-staging.arcforge.au/workspace"
  destinations               = [{ type = "public", uri = "clawrouter-staging.arcforge.au/workspace" }]
  allowed_idps               = [local.workspace_console_idp]
  policies                   = [{ id = cloudflare_zero_trust_access_policy.workspace_console[0].id, precedence = 1 }]
  http_only_cookie_attribute = true
  app_launcher_visible       = false
  session_duration           = "15m"
}

output "workspace_status_aud" {
  description = "Pin this separate Access audience in the reviewed staging Worker before serving status."
  value       = one(cloudflare_zero_trust_access_application.workspace_status[*].aud)
}
