variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/xforge-p4-backup.sops.yaml. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "account_id" {
  type        = string
  description = "The Arc Forge Cloudflare account (the same account as the state buckets)."
  default     = "fdc03af65091401927c0557d895df743"
}

variable "bucket_name" {
  description = "Private bucket for X Forge Perforce backups (restic repository)"
  type        = string
  default     = "xforge-p4-backup"
}

# R2 has no object versioning, so restic's prune frees space at once; the
# B2 bucket needed a lifecycle rule for that.
resource "cloudflare_r2_bucket" "p4_backup" {
  account_id    = var.account_id
  name          = var.bucket_name
  location      = "oc"
  storage_class = "Standard"

  lifecycle {
    prevent_destroy = true
  }
}
