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
