# Public ID from tofu/keycloak after verification of the private Staff issuer.
variable "clawrouter_staff_idp" {
  type    = string
  default = null
  validation {
    condition     = var.clawrouter_staff_idp == null || can(regex("^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$", var.clawrouter_staff_idp))
    error_message = "Pin the reviewed private Staff provider UUID."
  }
}

variable "clawrouter_staff_email" {
  description = "Exact email from the approved private Staff roster, supplied as a protected deployment input."
  type        = string
  sensitive   = true
  default     = null
}

locals {
  staff_username = "samuel"
  # Set only by reviewed source after live issuer and certificate readback.
  reviewed_staff_idp = null
  staff_console      = var.clawrouter_staff_idp != null
}

resource "cloudflare_zero_trust_access_policy" "samuel" {
  count            = local.staff_console ? 1 : 0
  account_id       = var.account_id
  name             = "ClawRouter Console: Samuel via private Staff"
  decision         = "allow"
  session_duration = "15m"
  include          = [{ email = { email = var.clawrouter_staff_email } }]
  require = [
    { login_method = { id = var.clawrouter_staff_idp } },
    { saml = {
      identity_provider_id = var.clawrouter_staff_idp
      attribute_name       = "staff_username"
      attribute_value      = local.staff_username
    } }
  ]
}
