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

data "cloudflare_account_api_token_permission_groups_list" "r2_write" {
  account_id = var.account_id
  name       = "Workers R2 Storage Bucket Item Write"
}

# R2 has no object versioning, so restic's prune frees space at once; the
# The former provider needed a lifecycle rule for that.
resource "cloudflare_r2_bucket" "p4_backup" {
  account_id    = var.account_id
  name          = var.bucket_name
  location      = "oc"
  storage_class = "Standard"

  lifecycle {
    prevent_destroy = true
  }
}

# Data-plane token for restic and rclone on the workstation: object read and
# write on this bucket only, no bucket admin, no IP limit (the workstation has
# no fixed address). Its S3 key pair is the token id and the SHA-256 of the
# token value (Cloudflare R2, Authentication). The value lives in this
# stack's state: that is why this stack is `main` class (README.md).
resource "cloudflare_account_token" "p4_backup" {
  account_id = var.account_id
  name       = "${var.bucket_name}-restic"

  policies = [{
    effect            = "allow"
    permission_groups = [{ id = one(data.cloudflare_account_api_token_permission_groups_list.r2_write.result).id }]
    resources = jsonencode({
      "com.cloudflare.edge.r2.bucket.${var.account_id}_default_${cloudflare_r2_bucket.p4_backup.name}" = "*"
    })
  }]
}
