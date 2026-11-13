variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/clawrouter-access.sops.yaml. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "account_id" {
  type        = string
  description = "Cloudflare account (the same account as the state buckets)."
  default     = "fdc03af65091401927c0557d895df743"
}

variable "hostname" {
  type        = string
  description = "ClawRouter's address. The router Worker is hand-deployed by wrangler; this stack holds only its Access locks."
  default     = "clawrouter.arcforge.au"
}

variable "people_paths" {
  type        = list(string)
  description = "The paths upstream ClawRouter puts behind a person's Access session (not /v1/admin, which has its own app)."
  default     = ["/dashboard", "/v1/session", "/v1/playground", "/v1/oauth/callback"]

  validation {
    condition     = length(var.people_paths) > 0 && alltrue([for p in var.people_paths : startswith(p, "/") && !startswith(p, "/v1/admin")])
    error_message = "Each people path starts with / and is not under /v1/admin."
  }

  validation {
    condition     = !contains(var.people_paths, "/") && !contains(var.people_paths, "/v1")
    error_message = "Never put the whole host or all of /v1 behind the people door: boxes call models there with their router key."
  }
}

variable "group_claim" {
  type        = string
  description = "The Arc Forge sign-in claim with the person's full group paths (tofu/keycloak groups.tf)."
  default     = "group_paths"
}

variable "admin_group_path" {
  type        = string
  description = "The full path of the router admin group in Arc Forge sign-in (tofu/keycloak var.clawrouter_admins, #1187; proved on Keycloak 26.8.1)."
  default     = "/clawrouter-admins"

  validation {
    condition     = startswith(var.admin_group_path, "/") && length(var.admin_group_path) > 1
    error_message = "Give the full group path, for example /clawrouter-admins."
  }
}

variable "factor_claim" {
  type        = string
  description = "The claim that names the sign-in factor (Keycloak's authentication method reference mapper; a security key sign-in gives [\"pwd\", \"hwk\"], #1187)."
  default     = "amr"
}

variable "factor_value" {
  type        = string
  description = "The factor value the router admin level needs: hwk = a hardware security key (Samuel, 13 November 2026)."
  default     = "hwk"

  validation {
    condition     = var.factor_value == "hwk"
    error_message = "The router admin level needs a hardware security key (hwk). A change of level is a policy decision for Samuel."
  }
}
