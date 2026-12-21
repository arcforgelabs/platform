variable "account_id" {
  type        = string
  description = "The Arc Forge Cloudflare account."
  default     = "fdc03af65091401927c0557d895df743"
}

variable "state_stacks" {
  type        = set(string)
  description = "Each stack that keeps its state in R2. Each gets its own bucket, so its plan token can read its own state and nothing else."
  # Every stack in the master build order, so one apply makes
  # every bucket and the apply token is minted and revoked once. Some stacks
  # are still in open pull requests (#171 console, keycloak, keycloak-host;
  # #192 edge-logs, edge-rules, zone-security; #198 prod-forge-openbao; #210
  # retire). An empty bucket costs nothing and changes no live system.
  # gateway-widgets is the single bucket admitted by the fixed #1184 job;
  # that job checks the full refreshed plan, never a target-filtered apply.
  # Retain xforge-b2 for encrypted state recovery only. Its source and jobs
  # are retired. Removing this entry would propose deleting the state bucket.
  default = [
    "arc-a2a", "bootstrap", "chatwoot-host", "ci-runner", "clawrouter-access", "clawrouter-router", "clawrouter-staging", "clawsweeper-worker", "console", "crabbox-coordinator", "customers", "docs-site", "edge-logs", "edge-rules", "estate", "gateway-widgets", "github", "grafana",
    "keycloak", "keycloak-host", "keycloak-rehearsal", "maintenance-gateway", "octopool", "prod-arc-node", "prod-forge-gateway", "prod-forge-gateway-next", "prod-forge-openbao", "retire", "writer-restore",
    "runner-canary", "staff-keycloak", "staff-keycloak-host", "stripe", "sure-host", "tailscale", "vultr-identities", "wazuh-host", "website", "work-gateway", "xforge-b2",
    "xforge-p4-backup", "zone-security",
  ]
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

  # OpenBao snapshots: long enough to find and roll
  # back a bad change.
  openbao_snapshot_retention_days = 35

  # Tailnet network flow logs: evidence, kept like the Wazuh
  # archive. The streaming writer gets a token for this bucket only.
  tailnet_log_retention_days = 365

  # Customer Keycloak nightly encrypted pg_dump:
  # the same restore window as the OpenBao snapshots.
  keycloak_backup_retention_days = 35

  # The console database's nightly copies: locked this long, then deleted
  # after console_pg_backup_delete_days (later than the lock).
  console_pg_backup_retention_days = 35
  console_pg_backup_delete_days    = 40

  # Wazuh evidence: each daily archive is kept for at least
  # 365 days. Same guard as the deploy log: the archive writer on wazuh-1
  # gets a token for this bucket only, objects read and write, no bucket
  # admin. A Cloudflare audit rule pages Samuel on any R2 lock change
  # (ansible/roles/wazuh-manager/files/rules/arcforge_cloud_audit.xml).
  wazuh_archive_retention_days = 365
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

# The arcforge.au site's build output (tofu/website). Made here for the same
# reason as arcforge-docs. Build output only: no prevent_destroy, and any push
# to arcforgelabs/website main fills it again. The leads are in D1, not here.
resource "cloudflare_r2_bucket" "website" {
  account_id    = var.account_id
  name          = "arcforge-website"
  location      = "oc"
  storage_class = "Standard"
}

# Cloudflare edge logs for Wazuh (tofu/edge-logs).
# Made here for the same reason as arcforge-docs: the bucket and its
# lifecycle rule need an account-wide R2 right. Short-lived evidence: Wazuh
# copies what it keeps, so R2 deletes each object after 30 days. No lock, no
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

# Plain box exports for the Platform console (platform#1052; tofu/console
# exports.tf binds it as BOX_EXPORTS). Made here for the same reason as
# arcforge-edge-logs: the bucket and its lifecycle rule need an account-wide
# R2 right. An export is a stock OpenClaw archive with no box key; its
# download link works for one day, and R2 deletes each object after 2 days.
# An import upload (imports/<box>/<ask>.tar.gz) waits here for its job; the
# console deletes it when the job ends, and this rule if it never ran.
# No other key: the console Worker writes it through its binding.
resource "cloudflare_r2_bucket" "box_exports" {
  account_id    = var.account_id
  name          = "arcforge-box-exports"
  location      = "oc"
  storage_class = "Standard"
}

resource "cloudflare_r2_bucket_lifecycle" "box_exports" {
  account_id  = var.account_id
  bucket_name = cloudflare_r2_bucket.box_exports.name

  rules = [{
    id         = "delete-after-2-days"
    enabled    = true
    conditions = { prefix = "" }
    delete_objects_transition = {
      condition = { type = "Age", max_age = 2 * 24 * 60 * 60 }
    }
    # An export or import upload that was not finished.
    abort_multipart_uploads_transition = {
      condition = { type = "Age", max_age = 24 * 60 * 60 }
    }
  }]
}

# OpenBao Raft snapshots, hourly (ansible/roles/openbao). Each snapshot is OpenBao's own encrypted data; the seal key is never
# here. The lock keeps every snapshot for 35 days, so a stolen writer key
# cannot wipe the restore points. No lifecycle delete yet: a snapshot is a
# few MB.
resource "cloudflare_r2_bucket" "openbao_snapshots" {
  account_id    = var.account_id
  name          = "arcforge-openbao-snapshots"
  location      = "oc"
  storage_class = "Standard"

  lifecycle {
    prevent_destroy = true
  }
}

resource "cloudflare_r2_bucket_lock" "openbao_snapshots" {
  account_id  = var.account_id
  bucket_name = cloudflare_r2_bucket.openbao_snapshots.name

  rules = [
    {
      id      = "retain-${local.openbao_snapshot_retention_days}-days"
      enabled = true
      prefix  = ""
      condition = {
        type            = "Age"
        max_age_seconds = local.openbao_snapshot_retention_days * 24 * 60 * 60
      }
    },
  ]

  lifecycle {
    prevent_destroy = true
  }
}

# Tailscale network flow log stream. Same guard as the Wazuh
# archive: the lock keeps each object for a year, and the stream writer gets
# object write on this bucket only, no bucket admin.
resource "cloudflare_r2_bucket" "tailnet_logs" {
  account_id    = var.account_id
  name          = "arcforge-tailnet-logs"
  location      = "oc"
  storage_class = "Standard"

  lifecycle {
    prevent_destroy = true
  }
}

resource "cloudflare_r2_bucket_lock" "tailnet_logs" {
  account_id  = var.account_id
  bucket_name = cloudflare_r2_bucket.tailnet_logs.name

  rules = [
    {
      id      = "retain-${local.tailnet_log_retention_days}-days"
      enabled = true
      prefix  = ""
      condition = {
        type            = "Age"
        max_age_seconds = local.tailnet_log_retention_days * 24 * 60 * 60
      }
    },
  ]

  lifecycle {
    prevent_destroy = true
  }
}

# Customer Keycloak backups (prod-keycloak, PR #171): nightly encrypted
# pg_dump. The lock keeps each dump for 35 days, so a stolen writer key
# cannot wipe the restore points. The writer key (object write on this
# bucket only) is kept in OpenBao at secret/keycloak-customer/r2-backup (kv-v2).
resource "cloudflare_r2_bucket" "keycloak_backups" {
  account_id    = var.account_id
  name          = "arcforge-keycloak-backups"
  location      = "oc"
  storage_class = "Standard"

  lifecycle {
    prevent_destroy = true
  }
}

resource "cloudflare_r2_bucket_lock" "keycloak_backups" {
  account_id  = var.account_id
  bucket_name = cloudflare_r2_bucket.keycloak_backups.name

  rules = [
    {
      id      = "retain-${local.keycloak_backup_retention_days}-days"
      enabled = true
      prefix  = ""
      condition = {
        type            = "Age"
        max_age_seconds = local.keycloak_backup_retention_days * 24 * 60 * 60
      }
    },
  ]

  lifecycle {
    prevent_destroy = true
  }
}

# Staff Keycloak backups (prod-staff-keycloak): the
# nightly pg_dump, sealed on the host to Samuel's three YubiKeys only (his
# choice, 3 Nov 2026), so neither the gateway nor this account can read it.
# Its own bucket and lock: the staff copy holds the keys that guard Linode
# and OpenBao. The writer key (object write on this bucket only) is minted by
# mint-token into /etc/arcforge/secrets/staff-keycloak/backup.env.
resource "cloudflare_r2_bucket" "staff_keycloak_backups" {
  account_id    = var.account_id
  name          = "arcforge-staff-keycloak-backups"
  location      = "oc"
  storage_class = "Standard"

  lifecycle {
    prevent_destroy = true
  }
}

resource "cloudflare_r2_bucket_lock" "staff_keycloak_backups" {
  account_id  = var.account_id
  bucket_name = cloudflare_r2_bucket.staff_keycloak_backups.name

  rules = [
    {
      id      = "retain-${local.keycloak_backup_retention_days}-days"
      enabled = true
      prefix  = ""
      condition = {
        type            = "Age"
        max_age_seconds = local.keycloak_backup_retention_days * 24 * 60 * 60
      }
    },
  ]

  lifecycle {
    prevent_destroy = true
  }
}

# The console database's nightly copy (#1909 step 4, ui/worker/pg/backup.ts,
# tofu/console backups.tf). The Worker writes it through its binding, so
# there is no writer key. The lock keeps each copy 35 days, so a stolen
# Worker cannot remove or overwrite a restore point; the delete rule then
# removes it after 40 days, because a copy holds customer rows. Each copy
# is AES-256-GCM ciphertext.
resource "cloudflare_r2_bucket" "console_pg_backups" {
  account_id    = var.account_id
  name          = "arcforge-console-pg-backups"
  location      = "oc"
  storage_class = "Standard"

  lifecycle {
    prevent_destroy = true
  }
}

resource "cloudflare_r2_bucket_lock" "console_pg_backups" {
  account_id  = var.account_id
  bucket_name = cloudflare_r2_bucket.console_pg_backups.name

  rules = [
    {
      id      = "retain-${local.console_pg_backup_retention_days}-days"
      enabled = true
      prefix  = ""
      condition = {
        type            = "Age"
        max_age_seconds = local.console_pg_backup_retention_days * 24 * 60 * 60
      }
    },
  ]

  lifecycle {
    prevent_destroy = true
  }
}

resource "cloudflare_r2_bucket_lifecycle" "console_pg_backups" {
  account_id  = var.account_id
  bucket_name = cloudflare_r2_bucket.console_pg_backups.name

  rules = [{
    id         = "delete-after-${local.console_pg_backup_delete_days}-days"
    enabled    = true
    conditions = { prefix = "" }
    delete_objects_transition = {
      condition = { type = "Age", max_age = local.console_pg_backup_delete_days * 24 * 60 * 60 }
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

# Wazuh evidence archive: one age-encrypted file per day from
# wazuh-1. The lock rule stops a delete or overwrite of an archive younger
# than 365 days, so a wazuh-1 or Linode takeover cannot erase old evidence.
resource "cloudflare_r2_bucket" "wazuh_archive" {
  account_id    = var.account_id
  name          = "arcforge-wazuh-archive"
  location      = "oc"
  storage_class = "Standard"

  lifecycle {
    prevent_destroy = true
  }
}

resource "cloudflare_r2_bucket_lock" "wazuh_archive" {
  account_id  = var.account_id
  bucket_name = cloudflare_r2_bucket.wazuh_archive.name

  rules = [
    {
      id      = "retain-${local.wazuh_archive_retention_days}-days"
      enabled = true
      prefix  = ""
      condition = {
        type            = "Age"
        max_age_seconds = local.wazuh_archive_retention_days * 24 * 60 * 60
      }
    },
  ]

  lifecycle {
    prevent_destroy = true
  }
}

# Octopool public Actions log cache. Bootstrap alone owns bucket administration.
resource "cloudflare_r2_bucket" "octopool_actions_logs" {
  account_id    = var.account_id
  name          = "arcforge-octopool-actions-logs"
  location      = "wnam"
  storage_class = "Standard"
  lifecycle { prevent_destroy = true }
}
