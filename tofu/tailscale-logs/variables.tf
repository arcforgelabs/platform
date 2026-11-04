variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's state passphrase from secrets/tofu-state/tailscale-logs.sops.yaml, set by platform-tofu."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "push_access_key_id" {
  type        = string
  sensitive   = true
  description = "R2 S3 writer access key id, limited to arcforge-tailnet-logs only. Supplied by the gateway runtime credential owner (#756)."

  validation {
    condition     = can(regex("^[0-9a-f]{32}$", var.push_access_key_id))
    error_message = "The R2 access key id must be a 32-character token id."
  }
}

variable "push_secret_access_key" {
  type        = string
  sensitive   = true
  description = "R2 S3 writer secret for arcforge-tailnet-logs only. Supplied by gateway runtime credentials (#756); never type or print it."

  validation {
    condition     = can(regex("^[0-9a-f]{64}$", var.push_secret_access_key))
    error_message = "The R2 S3 secret must be a 64-character SHA-256 value."
  }
}
