variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/edge-logs.sops.yaml. platform-tofu sets it; never type it."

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

variable "zone_name" {
  type        = string
  description = "The zone whose HTTP requests are pushed."
  default     = "arcforge.au"
}

variable "bucket_name" {
  type        = string
  description = "The R2 bucket that holds the edge logs. tofu/bootstrap makes it, with its 30-day delete rule."
  default     = "arcforge-edge-logs"
}

variable "push_access_key_id" {
  type        = string
  description = "S3 access key id of the arcforge-edge-logs-push token (its token id). platform-tofu sets it from the stack's env file; never type it."

  validation {
    condition     = can(regex("^[0-9a-f]{32}$", var.push_access_key_id))
    error_message = "The push access key id is a 32-character token id."
  }
}

variable "push_secret_access_key" {
  type        = string
  sensitive   = true
  description = "S3 secret access key of the arcforge-edge-logs-push token (the SHA-256 of its value). platform-tofu sets it from the stack's env file; never type it."

  validation {
    condition     = can(regex("^[0-9a-f]{64}$", var.push_secret_access_key))
    error_message = "The push secret access key is a 64-character SHA-256."
  }
}

variable "enabled" {
  type        = bool
  description = "Turn the push jobs on. Off keeps the jobs and the bucket but stops the push (and the cost)."
  default     = true
}
