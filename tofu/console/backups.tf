# The nightly copy of the console database (#1909 step 4,
# ui/worker/pg/backup.ts, plan docs/plans/planetscale-postgres.md).
# PlanetScale keeps its own backups for 2 days only, and its restore makes
# new passwords. This copy is ours, for 35 days.
#
# Each night at 16:30 UTC the Worker reads every console table as the system
# scope (one moment of the database), encrypts it with AES-256-GCM under
# PG_BACKUP_KEY, writes it to R2 arcforge-console-pg-backups and reads it
# back to check every table's count and checksum. A failure is a Worker
# error report (Sentry, then Grafana).
#
# The bucket and its 35-day lock are in tofu/bootstrap: making a bucket
# needs an account-wide R2 right that this stack's keys do not hold. The
# lock means a stolen Worker can neither remove nor overwrite a copy.
#
# No new login and no new box: the system scope already reads every row,
# and the key adds nothing that a stolen Worker does not already have. The
# key is in this stack's state (encrypted, in R2) and nowhere else: a lost
# state means the old copies cannot be opened, so keep a fresh copy after a
# rotation (taint random_bytes.console_pg_backup, apply; old copies keep
# the old key's key_id).
#
# Restore: the runner API's pg/restore (console_pg_setup on). write false
# is the restore test (temporary tables, always rolled back); write true
# loads the newest copy into an empty console schema after console-pg-setup
# on a new database.
#
# Off until console_pg_backups is true, after the bootstrap apply made the
# bucket. It needs console_pg too: the copy reads Postgres.

variable "console_pg_backups" {
  type        = bool
  description = "The nightly encrypted copy of the console Postgres to R2 arcforge-console-pg-backups (tofu/bootstrap). Needs console_pg."
  default     = false

  validation {
    condition     = !var.console_pg_backups || var.console_pg
    error_message = "console_pg_backups needs console_pg: the copy reads Postgres."
  }
}

# Register row console-pg-backup-key (docs/secrets/register.toml).
# prevent_destroy: turning console_pg_backups off would destroy the key and
# make every copy unreadable. The plan stops instead; to retire the copy,
# remove this guard in a reviewed PR first.
resource "random_bytes" "console_pg_backup" {
  count  = var.console_pg_backups ? 1 : 0
  length = 32

  lifecycle {
    prevent_destroy = true
  }
}

locals {
  backup_bindings = var.console_pg_backups ? [
    { type = "r2_bucket", name = "PG_BACKUPS", bucket_name = "arcforge-console-pg-backups" },
    { type = "secret_text", name = "PG_BACKUP_KEY", text = random_bytes.console_pg_backup[0].base64 },
  ] : []
}

# This resource owns every schedule for the console script. The Worker
# dispatches each schedule to its own workflow.
resource "cloudflare_workers_cron_trigger" "console" {
  for_each = var.console_pg_backups || local.chatwoot_bridge_on ? local.bundle : {}

  account_id  = var.account_id
  script_name = cloudflare_workers_script.console[each.key].script_name
  schedules = concat(
    var.console_pg_backups ? [{ cron = "30 16 * * *" }] : [],
    local.chatwoot_bridge_on ? [{ cron = "* * * * *" }] : [],
  )
}

# The copy key, for `platform-console pg-backup-key` only: root reads it and
# keeps it in OpenBao secret/console/pg-backup-key, a second holder outside
# this state (review B2 of #1918). Never printed.
output "console_pg_backup_key" {
  description = "The nightly copy's AES-256 key (base64), or null while console_pg_backups is off."
  sensitive   = true
  value       = var.console_pg_backups ? random_bytes.console_pg_backup[0].base64 : null
}
