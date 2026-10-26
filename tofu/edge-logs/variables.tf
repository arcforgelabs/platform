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
  description = "The R2 bucket that holds the edge logs."
  default     = "arcforge-edge-logs"
}

variable "retention_days" {
  type        = number
  description = "Days before R2 deletes a log object. Wazuh keeps its own 90 days and the evidence archive keeps a year."
  default     = 30

  validation {
    condition     = var.retention_days >= 7 && var.retention_days <= 90
    error_message = "Keep edge logs between 7 and 90 days in the bucket."
  }
}

variable "wazuh_reader_cidrs" {
  type        = list(string)
  description = "Public addresses of wazuh-1, in CIDR form. When set, the stack makes a read-only token for the bucket that works only from these addresses. Not secret."
  default     = []

  validation {
    condition     = alltrue([for c in var.wazuh_reader_cidrs : can(cidrhost(c, 0))])
    error_message = "Give each address in CIDR form, for example 203.0.113.10/32."
  }
}

variable "enabled" {
  type        = bool
  description = "Turn the push jobs on. Off keeps the jobs and the bucket but stops the push (and the cost)."
  default     = true
}
