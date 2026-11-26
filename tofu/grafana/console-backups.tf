# The console database's nightly copy (#1918, ui/worker/pg/backup.ts,
# tofu/console/backups.tf). Each day at 17:30 UTC, one hour after the
# Worker's copy, a timer on prod-forge-gateway (gateway-runner role,
# tasks/console-pg-watch.yml, platform-console pg-watch) reads the newest
# copy's time and runs a restore test (temporary tables, always rolled
# back). It writes three series into Alloy's text file folder. While the
# copy is off it writes nothing, so these rules are OK on no data. The rules
# are built by the rule group in security.tf, in the health folder.
#
# The Worker's own failure is an error report (Sentry). These rules also
# catch a copy that never ran: no cron, no binding, or a Worker that stopped.
#
# After the first good copy in production, console_pg_backups_live = true:
# then "check not run" also fires on no data (the file removed, Alloy on the
# gateway stopped, a label changed), so the watcher is itself watched
# (review C2 of #1919; plan, Cutover step 6).

variable "console_pg_backups_live" {
  type        = bool
  description = "True after the first good nightly copy of the console database in production: the copy check then alerts on no data too."
  default     = false
}

locals {
  console_backup_annotations = {
    runbook = "https://github.com/arcforgelabs/platform/blob/main/tofu/console/README.md#nightly-copy"
  }

  # Same shape as local.security_rules, plus the runbook (element 7).
  console_backup_rules = {
    # 26 hours: one missed night. A newest time of 0 (no copy at all) fires too.
    "Console database copy old" = [
      local.prom,
      "time() - max(arcforge_console_pg_backup_newest_timestamp_seconds{collector=\"alloy\"}) > bool 93600",
      "high", "0s", "OK",
      "No nightly copy of the console database in 26 hours",
      "gt",
      local.console_backup_annotations,
    ]
    # 50 hours: two failed daily tests in a row.
    "Console database restore test failing" = [
      local.prom,
      "time() - max(arcforge_console_pg_restore_test_last_success_timestamp_seconds{collector=\"alloy\"}) > bool 180000",
      "high", "0s", "OK",
      "No good restore test of the console database copy in 50 hours",
      "gt",
      local.console_backup_annotations,
    ]
    "Console database copy check not run" = [
      local.prom,
      "time() - max(arcforge_console_pg_watch_last_run_timestamp_seconds{collector=\"alloy\"}) > bool 180000",
      "high", "0s", var.console_pg_backups_live ? "Alerting" : "OK",
      "The daily check of the console database copy has not run in 50 hours",
      "gt",
      local.console_backup_annotations,
    ]
  }
}
