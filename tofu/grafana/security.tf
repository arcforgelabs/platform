# Security alerts (platform#185, handover steps 7 and 8). Grafana Cloud is
# the one pager: Wazuh only detects. Which event is critical or high is
# decided once, in the Wazuh rules (ansible/roles/wazuh-manager/files/rules): a
# critical rule carries group arcforge_critical and level 15, a high one
# level 12 or more. Grafana reads every Wazuh alert from Loki
# ({source="wazuh"}, shipped by Alloy on wazuh-1) and pages on those two
# marks. The chain rules (7f) read Alloy's own metrics, so they still fire
# when wazuh-1 is down.
#
# The existing "backup" rules in folder arcforge-monitoring are not in this
# stack and are not changed.

resource "grafana_folder" "security" {
  title = "arcforge-security"
  uid   = "arcforge-security"
}

# Critical: page now. Phone push through Grafana IRM when the integration
# exists, and email.
resource "grafana_contact_point" "samuel_critical" {
  name = "samuel-critical"

  email {
    addresses    = [var.samuel_email]
    single_email = true
    subject      = "[CRITICAL] {{ .CommonLabels.alertname }} {{ .CommonLabels.rule_description }}"
  }

  dynamic "oncall" {
    for_each = var.irm_integration_url == "" ? [] : [var.irm_integration_url]
    content {
      url = oncall.value
    }
  }
}

# High: email. The monitoring plan's alert-sync (platform#155) turns each
# firing alert into a GitHub issue by reading Grafana, so no webhook and no
# GitHub token live here.
resource "grafana_contact_point" "samuel_high" {
  name = "samuel-high"

  email {
    addresses    = [var.samuel_email]
    single_email = true
    subject      = "[high] {{ .CommonLabels.alertname }} {{ .CommonLabels.rule_description }}"
  }
}

# The notification tree. The live tree has no routes today (root receiver
# "empty", read 26 Oct 2026); the backup rules use rule-level routing, which
# this tree does not change.
resource "grafana_notification_policy" "root" {
  contact_point = grafana_contact_point.samuel_high.name
  group_by      = ["grafana_folder", "alertname"]

  policy {
    matcher {
      label = "severity"
      match = "="
      value = "critical"
    }
    contact_point   = grafana_contact_point.samuel_critical.name
    group_by        = ["alertname", "rule_id", "agent_name"]
    group_wait      = "0s"
    group_interval  = "1m"
    repeat_interval = "1h"
  }

  policy {
    matcher {
      label = "severity"
      match = "="
      value = "high"
    }
    contact_point   = grafana_contact_point.samuel_high.name
    group_by        = ["alertname"]
    group_wait      = "30s"
    group_interval  = "5m"
    repeat_interval = "12h"
  }
}

locals {
  loki = "grafanacloud-logs"
  prom = "grafanacloud-prom"
  # Grafana Cloud's own usage numbers (series, bytes) for the bill.
  usage = "grafanacloud-usage"

  # Fields from each Wazuh alert line, as labels of the alert only (not of
  # the Loki stream).
  wazuh_fields = "json rule_id=\"rule.id\", rule_level=\"rule.level\", rule_description=\"rule.description\", agent_name=\"agent.name\""

  # name => [datasource, query, severity, for, no-data state, summary, fires when value is "gt" 0 or "lt" 1]
  security_rules = {
    "Wazuh critical event" = [
      local.loki,
      "sum by (rule_id, rule_description, agent_name) (count_over_time({source=\"wazuh\"} |= \"arcforge_critical\" | ${local.wazuh_fields} [5m]))",
      "critical", "0s", "OK",
      "Wazuh rule {{ $labels.rule_id }} on {{ $labels.agent_name }}: {{ $labels.rule_description }}",
      "gt",
    ]
    "Wazuh high event" = [
      local.loki,
      "sum by (rule_id, rule_description, agent_name) (count_over_time({source=\"wazuh\"} != \"arcforge_critical\" | ${local.wazuh_fields} | rule_level >= 12 [5m]))",
      "high", "0s", "OK",
      "Wazuh rule {{ $labels.rule_id }} (level 12+) on {{ $labels.agent_name }}: {{ $labels.rule_description }}",
      "gt",
    ]
    # 7f: the chain itself. The manager writes a heartbeat alert every 5
    # minutes (rule 100499), so silence means wazuh-1 or its Alloy is down.
    "No Wazuh alerts in Loki" = [
      local.loki,
      "sum(count_over_time({source=\"wazuh\"}[15m]))",
      "critical", "0s", "Alerting",
      "No Wazuh alert line reached Loki in 15 minutes: wazuh-1, its Alloy or the path is down",
      "lt",
    ]
    "Host silent" = [
      local.prom,
      "time() - max by (host) (last_over_time(timestamp(up{collector=\"alloy\"})[1d:1m])) > 900",
      "high", "0s", "OK",
      "{{ $labels.host }}: no Alloy metrics for 15 minutes",
      "gt",
    ]
    "Cloud audit poller stale" = [
      local.prom,
      "time() - max by (source) (cloud_audit_last_success_timestamp{collector=\"alloy\"}) > 600",
      "high", "0s", "OK",
      "Cloud audit source {{ $labels.source }}: no successful read for 10 minutes",
      "gt",
    ]
    "Wazuh agent disconnected" = [
      local.loki,
      "sum by (agent_name) (count_over_time({source=\"wazuh\"} | ${local.wazuh_fields} | rule_id=~\"504|506\" [10m]))",
      "high", "0s", "OK",
      "Wazuh agent {{ $labels.agent_name }} disconnected or stopped",
      "gt",
    ]
    # OpenBao health (refinement 3). Metric names follow OpenBao 2.x
    # Prometheus output (vault_ prefix); check each against the live box.
    "OpenBao down" = [
      local.prom,
      "max by (host) (up{job=\"openbao\",collector=\"alloy\"})",
      "critical", "3m", "OK",
      "{{ $labels.host }}: OpenBao does not answer its metrics request",
      "lt",
    ]
    "OpenBao sealed" = [
      local.prom,
      "max by (host) (vault_core_unsealed{job=\"openbao\",collector=\"alloy\"})",
      "critical", "2m", "OK",
      "{{ $labels.host }}: OpenBao is sealed and serves no secret",
      "lt",
    ]
    # Every audit device failed, so OpenBao refuses the request too.
    "OpenBao audit write failure" = [
      local.prom,
      "sum by (host) (increase(vault_audit_log_request_failure{job=\"openbao\",collector=\"alloy\"}[5m]))",
      "critical", "0s", "OK",
      "{{ $labels.host }}: OpenBao could not write its audit log",
      "gt",
    ]
    # Production voters share one backup stream; a standby's old timestamp
    # must not page after leadership moves. Other OpenBao hosts (unseal/drill)
    # keep independent backup domains, including pre-cluster host-only metrics.
    "OpenBao snapshot old" = [
      local.prom,
      "time() - max by (cluster) (label_replace(label_replace(openbao_snapshot_last_success_timestamp_seconds{collector=\"alloy\"}, \"cluster\", \"$1\", \"host\", \"(.*)\"), \"cluster\", \"$1\", \"host\", \"(prod-forge-openbao)(-[23])?\")) > bool 7200",
      "high", "0s", "OK",
      "{{ $labels.cluster }}: no OpenBao snapshot reached R2 in 2 hours",
      "gt",
    ]
    "Evidence archive stale" = [
      local.prom,
      "time() - max(wazuh_archive_last_success_timestamp{collector=\"alloy\"}) > 93600",
      "high", "0s", "OK",
      "No Wazuh evidence archive reached R2 in 26 hours",
      "gt",
    ]
    # Pro plan (Samuel, 26 Oct 2026): 10k series included, then US$6.50
    # per 1k. Above var.series_budget the bill is past the agreed estimate.
    "Grafana Cloud series over budget" = [
      local.usage,
      "max(grafanacloud_instance_active_series) > ${var.series_budget}",
      "warning", "1h", "OK",
      "Grafana Cloud has more than ${var.series_budget} active metric series: the Pro bill is above the agreed estimate",
      "gt",
    ]
  }
}

# One rule group per folder, all built the same way: query A, reduce B (last
# value), threshold C. A rule fires when B is above 0 ("gt") or below 1
# ("lt"). Keycloak's rules are in keycloak.tf, host health in health.tf.
resource "grafana_rule_group" "group" {
  for_each = {
    security = { folder = grafana_folder.security.uid, rules = merge(local.security_rules, local.dns_rules) }
    keycloak = { folder = grafana_folder.keycloak.uid, rules = merge(local.keycloak_rules, local.public_signin_rules) }
    health   = { folder = grafana_folder.health.uid, rules = merge(local.health_rules, local.public_page_rules) }
  }

  name             = each.key
  folder_uid       = each.value.folder
  interval_seconds = 60

  dynamic "rule" {
    for_each = each.value.rules
    content {
      name           = rule.key
      condition      = "C"
      for            = rule.value[3]
      no_data_state  = rule.value[4]
      exec_err_state = "Error"

      labels = {
        severity = rule.value[2]
        class    = each.key
      }
      annotations = {
        summary = rule.value[5]
        runbook = "https://github.com/arcforgelabs/platform/blob/main/ansible/roles/wazuh-manager/README.md"
      }

      data {
        ref_id         = "A"
        datasource_uid = rule.value[0]
        relative_time_range {
          from = 900
          to   = 0
        }
        model = jsonencode({
          refId     = "A"
          expr      = rule.value[1]
          queryType = "instant"
          instant   = true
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
          reducer    = "last"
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
          conditions = [{ evaluator = { type = rule.value[6], params = [rule.value[6] == "lt" ? 1 : 0] } }]
        })
      }
    }
  }
}
