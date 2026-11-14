# Console errors (Samuel, 14 Nov 2026): the console page and Worker send
# their errors to the Sentry project "console" (ui/worker/errors.ts,
# tofu/console sentry_dsn). Grafana reads Sentry through the official Sentry
# data source and alerts on the usual routes, so Grafana stays the one
# alert engine. Off until sentry_enabled (README, Sentry gate).
#
#   Sentry project console --(read-only token)--> Sentry data source
#     -> "Console error": a new unresolved console issue -> high email
#     -> "Sentry use past the upgrade line": errors this month > 2,500 -> warning
#
# The upgrade line is Samuel's rule (14 Nov 2026): move to the paid Sentry
# Team plan when use passes half the free limit (5,000 errors a month), or
# when a second person needs a seat.

locals {
  sentry = var.sentry_enabled ? 1 : 0
}

# The plugin from the Grafana catalogue. Needs the Cloud access policy token
# to hold stack-plugins:read and stack-plugins:write (README, Sentry gate).
resource "grafana_cloud_plugin_installation" "sentry" {
  count = local.sentry

  stack_slug = var.stack_slug
  slug       = "grafana-sentry-datasource"
  version    = var.sentry_plugin_version
}

resource "grafana_data_source" "sentry" {
  count = local.sentry

  type = "grafana-sentry-datasource"
  name = "Sentry"
  uid  = "arcforge-sentry"

  json_data_encoded = jsonencode({
    url     = "https://sentry.io"
    orgSlug = var.sentry_org
  })
  secure_json_data_encoded = jsonencode({
    authToken = var.sentry_read_token
  })

  depends_on = [grafana_cloud_plugin_installation.sentry]
}

resource "grafana_folder" "console" {
  count = local.sentry

  title = "arcforge-console"
  uid   = "arcforge-console"
}

resource "grafana_rule_group" "console" {
  count = local.sentry

  name             = "console"
  folder_uid       = grafana_folder.console[0].uid
  interval_seconds = 300

  # A console issue Sentry first saw in the last 15 minutes. One email per
  # new issue group; Sentry groups repeats of one error into one issue.
  rule {
    name           = "Console error"
    condition      = "C"
    for            = "0s"
    no_data_state  = "OK"
    exec_err_state = "Error"

    labels = {
      severity = "high"
      class    = "console"
    }
    annotations = {
      summary = "A new error in the Platform console. Open the Sentry project console for the stack and the page."
      runbook = "https://github.com/arcforgelabs/platform/blob/main/tofu/grafana/README.md#sentry-gate"
    }

    data {
      ref_id         = "A"
      datasource_uid = grafana_data_source.sentry[0].uid
      relative_time_range {
        from = 900
        to   = 0
      }
      model = jsonencode({
        refId        = "A"
        queryType    = "issues"
        projectIds   = [var.sentry_console_project_id]
        environments = []
        issuesQuery  = "is:unresolved firstSeen:-15m"
        issuesSort   = "date"
        issuesLimit  = 100
      })
    }

    data {
      ref_id         = "B"
      datasource_uid = "__expr__"
      relative_time_range {
        from = 0
        to   = 0
      }
      model = jsonencode({
        refId      = "B"
        type       = "reduce"
        expression = "A"
        reducer    = "count"
      })
    }

    data {
      ref_id         = "C"
      datasource_uid = "__expr__"
      relative_time_range {
        from = 0
        to   = 0
      }
      model = jsonencode({
        refId      = "C"
        type       = "threshold"
        expression = "B"
        conditions = [{ evaluator = { type = "gt", params = [0] } }]
      })
    }
  }

  # Errors Sentry kept in the last 30 days, all projects of the
  # organisation, against the upgrade line.
  rule {
    name           = "Sentry use past the upgrade line"
    condition      = "C"
    for            = "0s"
    no_data_state  = "OK"
    exec_err_state = "Error"

    labels = {
      severity = "warning"
      class    = "console"
    }
    annotations = {
      summary = "Sentry kept more than ${var.sentry_upgrade_line} errors in 30 days. Samuel's rule: ask to move to the Sentry Team plan."
      runbook = "https://github.com/arcforgelabs/platform/blob/main/tofu/grafana/README.md#sentry-gate"
    }

    data {
      ref_id         = "A"
      datasource_uid = grafana_data_source.sentry[0].uid
      relative_time_range {
        from = 2592000
        to   = 0
      }
      model = jsonencode({
        refId         = "A"
        queryType     = "statsV2"
        projectIds    = []
        statsFields   = ["sum(quantity)"]
        statsGroupBy  = []
        statsCategory = ["error"]
        statsOutcome  = ["accepted"]
        statsReason   = []
        statsInterval = "1d"
      })
    }

    data {
      ref_id         = "B"
      datasource_uid = "__expr__"
      relative_time_range {
        from = 0
        to   = 0
      }
      model = jsonencode({
        refId      = "B"
        type       = "reduce"
        expression = "A"
        reducer    = "sum"
      })
    }

    data {
      ref_id         = "C"
      datasource_uid = "__expr__"
      relative_time_range {
        from = 0
        to   = 0
      }
      model = jsonencode({
        refId      = "C"
        type       = "threshold"
        expression = "B"
        conditions = [{ evaluator = { type = "gt", params = [var.sentry_upgrade_line] } }]
      })
    }
  }
}
