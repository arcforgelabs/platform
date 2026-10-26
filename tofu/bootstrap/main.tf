variable "account_id" {
  type        = string
  description = "The Arc Forge Cloudflare account."
  default     = "fdc03af65091401927c0557d895df743"
}

variable "state_stacks" {
  type        = set(string)
  description = "Each stack that keeps its state in R2. Each gets its own bucket, so its plan token can read its own state and nothing else."
  default     = ["bootstrap", "customers", "docs-site", "edge-logs", "edge-rules", "github", "prod-arc-node", "staff-keycloak", "staff-keycloak-host", "tailscale", "xforge-b2", "xforge-p4-backup", "zone-security"]
}

variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/bootstrap.sops.yaml. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

locals {
  # The deploy log keeps each record for at least 400 days (GitOps Plan, Audit
  # and drift). While the lock rule is in place, R2 refuses to delete or
  # overwrite a record younger than that. Any token with R2 write on the
  # account can remove the rule, so: the deploy-log writer gets a token for
  # this bucket only, with object read and write and no bucket admin; and
  # this stack's apply token is revoked after each apply (README.md).
  deploy_log_retention_days = 400
}

# OpenTofu state, one bucket per stack, key terraform.tfstate. A Cloudflare
# token can be limited to one bucket but not to a prefix, so a bucket per
# stack is what lets each stack's plan read only its own state. Each state
# file is also encrypted by OpenTofu with that stack's own passphrase, so R2
# holds ciphertext only. R2 has no object versioning, and these buckets have
# no lock: a lock would also stop OpenTofu from writing new state.
resource "cloudflare_r2_bucket" "state" {
  for_each = var.state_stacks

  account_id    = var.account_id
  name          = "arcforge-platform-tfstate-${each.key}"
  location      = "oc"
  storage_class = "Standard"

  lifecycle {
    prevent_destroy = true
  }
}

# The docs site's build output (tofu/docs-site). It is made here, not in that
# stack, because making a bucket needs Workers R2 Storage Write on the
# account, and a key with that right can read and write every bucket here,
# remove the deploy-log lock included. This stack's apply token is revoked
# after each apply; docs-site's keys, which stay on the gateway, then need no
# account R2 right. Build output only: no prevent_destroy, and any push to
# arcforgelabs/docs fills it again.
resource "cloudflare_r2_bucket" "docs_site" {
  account_id    = var.account_id
  name          = "arcforge-docs"
  location      = "oc"
  storage_class = "Standard"
}

# Cloudflare edge logs for Wazuh (tofu/edge-logs, platform#191). Made here
# for the same reason as arcforge-docs: the bucket and its lifecycle rule
# need an account-wide R2 right. Short-lived evidence: Wazuh copies what it
# keeps, so R2 deletes each object after 30 days. No lock, no
# prevent_destroy.
resource "cloudflare_r2_bucket" "edge_logs" {
  account_id    = var.account_id
  name          = "arcforge-edge-logs"
  location      = "oc"
  storage_class = "Standard"
}

resource "cloudflare_r2_bucket_lifecycle" "edge_logs" {
  account_id  = var.account_id
  bucket_name = cloudflare_r2_bucket.edge_logs.name

  rules = [{
    id         = "delete-after-30-days"
    enabled    = true
    conditions = { prefix = "" }
    delete_objects_transition = {
      condition = { type = "Age", max_age = 30 * 24 * 60 * 60 }
    }
  }]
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

  lifecycle {
    prevent_destroy = true
  }
}
