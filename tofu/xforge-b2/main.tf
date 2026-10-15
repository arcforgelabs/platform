variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/xforge-b2.sops.yaml. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "bucket_name" {
  description = "Private bucket for X Forge Perforce backups (restic repository)"
  type        = string
  default     = "xforge-p4-backup"
}

resource "b2_bucket" "p4_backup" {
  bucket_name = var.bucket_name
  bucket_type = "allPrivate"

  # Keep only the last version: restic prunes its own data, so hidden
  # versions would only be paid-for garbage.
  lifecycle_rules {
    file_name_prefix             = ""
    days_from_hiding_to_deleting = 1
  }
}

# Data-plane key for restic/rclone on the workstation. Scoped to one bucket;
# cannot create buckets or keys. B2 returns the key's secret only when it is
# made, so it lives in this stack's state: that is why this stack is `main`
# class (README.md).
# Uses the deprecated single-bucket `bucket_id` on purpose: keys made with
# `bucket_ids` are multi-bucket keys, which B2 only accepts on native API v4.
# rclone's and restic's b2 backends authorise on v1-v3 and fail with
# "not currently supported on API version number N".
resource "b2_application_key" "p4_backup" {
  key_name  = "${var.bucket_name}-restic"
  bucket_id = b2_bucket.p4_backup.bucket_id
  capabilities = [
    "listBuckets",
    "readBuckets",
    "listFiles",
    "readFiles",
    "writeFiles",
    "deleteFiles",
  ]
}
