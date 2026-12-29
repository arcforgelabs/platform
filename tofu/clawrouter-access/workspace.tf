# Keep staging and administration independent. Only attach Console after proof.
variable "prepare_workspace_console" {
  type    = bool
  default = false
}

locals {
  workspace_console_idp = "378de144-7939-45fd-a9a7-027d372644e8"
}

resource "cloudflare_zero_trust_access_policy" "workspace_console" {
  for_each = var.prepare_workspace_console ? {
    status = "clawrouter-viewers"
    admin  = "clawrouter-admins"
  } : {}
  account_id       = var.account_id
  name             = "ClawRouter - Workspace ${each.key}"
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
        local.staff_console && local.staff_provider_matches &&
        local.workspace_console_idp != var.clawrouter_staff_idp &&
        var.hostname == "clawrouter.arcforge.au"
      )
      error_message = "Keep the reviewed private Staff provider and Console during migration."
    }
  }
  include = [{ email_domain = { domain = "arcforge.au" } }]
  require = [
    # Existing organisation Gateway check, not consumer WARP.
    { device_posture = { integration_uid = "fd8aec6a-85c7-4729-9e64-507807710709" } },
    { login_method = { id = local.workspace_console_idp } },
    { saml = {
      identity_provider_id = local.workspace_console_idp
      attribute_name       = "clawrouter_roles"
      attribute_value      = each.value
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
  policies                   = [{ id = cloudflare_zero_trust_access_policy.workspace_console["status"].id, precedence = 1 }]
  http_only_cookie_attribute = true
  app_launcher_visible       = false
  session_duration           = "15m"
}

output "workspace_status_aud" {
  description = "Use this audience only for staging status."
  value       = one(cloudflare_zero_trust_access_application.workspace_status[*].aud)
}
