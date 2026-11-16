variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/edge-rules.sops.yaml. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "zone_name" {
  type        = string
  description = "The zone whose custom-rule and rate-limit phases this stack owns."
  default     = "arcforge.au"
}

variable "accounts_hostname" {
  type        = string
  description = "The public sign-in address (customer Keycloak, tofu/keycloak-host in PR #171)."
  default     = "accounts.arcforge.au"

  validation {
    condition     = endswith(var.accounts_hostname, ".${var.zone_name}") && !startswith(var.accounts_hostname, "http")
    error_message = "Give a host name in the zone, with no https:// and no path."
  }
}

variable "login_rate_limit" {
  type = object({
    requests_per_period = number
    period              = number
    mitigation_timeout  = number
  })
  description = "Requests from one IP to the Keycloak sign-in and token paths before Cloudflare blocks it. The default fits the Free plan (period 10 s, block 10 s). On Pro or above, raise period and timeout."
  default = {
    requests_per_period = 10
    period              = 10
    mitigation_timeout  = 10
  }

  validation {
    condition     = contains([10, 60, 120, 300, 600, 3600], var.login_rate_limit.period)
    error_message = "period must be one of the API values 10, 60, 120, 300, 600 or 3600."
  }

  validation {
    condition     = contains([10, 60, 120, 300, 600, 3600, 86400], var.login_rate_limit.mitigation_timeout)
    error_message = "mitigation_timeout must be one of 10, 60, 120, 300, 600, 3600 or 86400 (block needs a non-zero timeout)."
  }

  validation {
    condition     = var.login_rate_limit.requests_per_period >= 2
    error_message = "requests_per_period must be 2 or more."
  }
}

variable "console_hostname" {
  type        = string
  description = "The customer console (tofu/console). A sign-in that starts on the accounts host with no app to return to ends here."
  default     = "platform.arcforge.au"

  validation {
    condition     = endswith(var.console_hostname, ".${var.zone_name}") && !startswith(var.console_hostname, "http")
    error_message = "Give a host name in the zone, with no https:// and no path."
  }
}
