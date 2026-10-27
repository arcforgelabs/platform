variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/zone-security.sops.yaml. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "zone_name" {
  type        = string
  description = "The zone this stack hardens."
  default     = "arcforge.au"
}

variable "ssl_mode" {
  type        = string
  description = "How Cloudflare checks the origin certificate for proxied records. strict needs a valid certificate on every proxied origin; check the proxied records before the first apply (README.md)."
  default     = "strict"

  validation {
    condition     = contains(["full", "strict"], var.ssl_mode)
    error_message = "Use full or strict. off and flexible send traffic to the origin unencrypted."
  }
}
