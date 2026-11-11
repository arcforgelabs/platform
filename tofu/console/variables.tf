variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/console.sops.yaml. platform-tofu sets it; never type it."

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

variable "team_name" {
  type        = string
  description = "The Zero Trust team name."
  default     = "steep-queen-0096"
}

variable "hostname" {
  type        = string
  description = "The Platform console address (Samuel, 11 Nov 2026; was console.arcforge.au)."
  default     = "platform.arcforge.au"
}

variable "claw_zone_name" {
  type        = string
  description = "The zone of the customer claws (tofu/customers)."
  default     = "arcforge.space"
}

variable "customers_dir" {
  type        = string
  description = "The customer files, one per claw."
  default     = "../../customers"
}

variable "zone_name" {
  type        = string
  description = "The zone that holds the console address."
  default     = "arcforge.au"
}

variable "console_bundle_dir" {
  type        = string
  description = "The unpacked, checksum-checked arcforgelabs/console release bundle (dist/ and dist-worker/). platform-tofu sets it; empty means no Worker."
  default     = ""
}

variable "serve_hostname" {
  type        = bool
  description = "Attach the Worker to the console address. Keep false until the Worker passes its test on the Access app."
  default     = false
}
