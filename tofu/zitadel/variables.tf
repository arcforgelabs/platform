variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/zitadel.sops.yaml. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "zitadel_domain" {
  type        = string
  description = "The Zitadel instance's own name, for example arcforge-abc123.zitadel.cloud, or login.arcforge.au once that custom domain is live. platform-tofu sets it from the stack's env file."

  validation {
    condition     = can(regex("^[a-z0-9.-]+\\.[a-z]{2,}$", var.zitadel_domain)) && !startswith(var.zitadel_domain, "http")
    error_message = "Give the host name only, with no https:// and no path."
  }
}

variable "zitadel_key_json" {
  type        = string
  sensitive   = true
  description = "JSON key of the Zitadel service user platform-tofu. platform-tofu sets it from the stack's env file; never type it."
}

variable "account_id" {
  type        = string
  description = "Cloudflare account (the same account as the state buckets)."
  default     = "fdc03af65091401927c0557d895df743"
}

variable "team_name" {
  type        = string
  description = "The Zero Trust team name. Cloudflare Access returns each sign-in to its callback."
  default     = "steep-queen-0096"
}

variable "portal_hostname" {
  type        = string
  description = "The customer portal address, for example console.arcforge.au. Empty until the portal is built: then no portal app is made."
  default     = ""
}
