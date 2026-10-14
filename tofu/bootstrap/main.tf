variable "account_id" {
  type        = string
  description = "The Arc Forge Cloudflare account."
  default     = "fdc03af65091401927c0557d895df743"
}

variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "The OpenTofu state passphrase from secrets/tofu-state.sops.yaml. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

locals {
  # The deploy log keeps each record for at least 400 days (GitOps Plan, Audit
  # and drift). While the lock rule is in place, R2 refuses to delete or
  # overwrite a record younger than that. A token that can write bucket
  # settings can remove the rule; only this stack's apply token can, and it
  # lives root-only on the gateway.
  deploy_log_retention_days = 400
}

# OpenTofu state for every platform stack, one key per stack:
# <stack>/terraform.tfstate. Each state file is encrypted by OpenTofu before
# upload, so R2 holds ciphertext only. R2 has no object versioning, so this
# bucket has no lock: a lock would also stop OpenTofu from writing new state.
resource "cloudflare_r2_bucket" "state" {
  account_id    = var.account_id
  name          = "arcforge-platform-tfstate"
  location      = "oc"
  storage_class = "Standard"

  lifecycle {
    prevent_destroy = true
  }
}

# One record for each plan, apply, reconcile and bypass, keyed by commit.
resource "cloudflare_r2_bucket" "deploy_log" {
  account_id    = var.account_id
  name          = "arcforge-platform-deploy-log"
  location      = "oc"
  storage_class = "Standard"

  lifecycle {
    prevent_destroy = true
  }
}

resource "cloudflare_r2_bucket_lock" "deploy_log" {
  account_id  = var.account_id
  bucket_name = cloudflare_r2_bucket.deploy_log.name

  rules = [
    {
      id      = "retain-${local.deploy_log_retention_days}-days"
      enabled = true
      prefix  = ""
      condition = {
        type            = "Age"
        max_age_seconds = local.deploy_log_retention_days * 24 * 60 * 60
      }
    },
  ]
}
