variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/arc-a2a.sops.yaml. platform-tofu sets it; never type it."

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
  description = "Arc's Gateway address on Haven. Its main Access app is hand-built (platform#127); this stack adds only the A2A path."
  default     = "team.arcforge.au"
}

variable "peer" {
  type        = string
  description = "The one A2A peer name, as Arc's channels.a2a.peers key. Upstream: a lowercase letter or digit, then letters, digits, . _ or -, up to 64."
  default     = "claude"

  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9._-]{0,63}$", var.peer))
    error_message = "The peer name must match upstream's rule: ^[a-z0-9][a-z0-9._-]{0,63}$."
  }
}
