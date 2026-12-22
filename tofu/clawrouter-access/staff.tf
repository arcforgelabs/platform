# Public ID from tofu/keycloak after verification of the private Staff issuer.
variable "clawrouter_staff_idp" {
  type    = string
  default = null
  validation {
    condition     = var.clawrouter_staff_idp == null || can(regex("^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$", var.clawrouter_staff_idp))
    error_message = "Pin the reviewed private Staff provider UUID."
  }
}

variable "samuel_email" {
  description = "Exact email from the approved private Staff roster, supplied as a protected deployment input."
  type        = string
  sensitive   = true
  default     = null
}

locals {
  staff_username = "samuel"
  # Set only by reviewed source after live issuer and certificate readback.
  reviewed_staff_idp     = "dd1f6228-5a84-491c-93c5-5eb8e1668e66"
  staff_provider_matches = local.reviewed_staff_idp != null && var.clawrouter_staff_idp == local.reviewed_staff_idp
  staff_email_matches    = try(split("@", var.samuel_email) == tolist([local.staff_username, "arcforge.au"]), false)
  staff_console          = var.clawrouter_staff_idp != null
}

resource "cloudflare_zero_trust_access_policy" "samuel" {
  count            = local.staff_console ? 1 : 0
  account_id       = var.account_id
  name             = "ClawRouter Console: Samuel via private Staff"
  decision         = "allow"
  session_duration = "15m"
  lifecycle {
    precondition {
      condition     = local.staff_provider_matches
      error_message = "Staff input check failed. The provider does not match the verified ID."
    }
    precondition {
      condition     = var.samuel_email != null
      error_message = "Staff input check failed. The protected email is missing."
    }
    precondition {
      condition     = var.samuel_email == null || var.samuel_email != ""
      error_message = "Staff input check failed. The protected email is empty."
    }
    precondition {
      condition     = var.samuel_email == null || var.samuel_email == "" || local.staff_email_matches
      error_message = "Staff input check failed. The protected email does not match the approved account."
    }
  }
  include = [{ email = { email = var.samuel_email } }]
  require = [
    { login_method = { id = var.clawrouter_staff_idp } },
    { saml = {
      identity_provider_id = var.clawrouter_staff_idp
      attribute_name       = "staff_username"
      attribute_value      = local.staff_username
    } }
  ]
}
