# Security alerts (handover steps 7 and 8). Grafana Cloud is
# the one pager: Wazuh only detects. Which event is critical or high is
# decided once, in the Wazuh rules (ansible/roles/wazuh-manager/files/rules): a
# critical rule carries group arcforge_critical and level 15, a high one
# level 12 or more. Grafana reads every Wazuh alert from Loki
# ({source="wazuh"}, shipped by Alloy on wazuh-1) and pages on those two
# marks. The chain rules (7f) read Alloy's own metrics, so they still fire
# when wazuh-1 is down.
#
# The old hand-made "backup" rules and the arcforge-monitoring folder are
# gone. Still outside this stack: the hand-made contact point samuel-email,
# the receiver "empty" and the Knowledge Graph (Asserts) rules, which route
# at rule level (README.md, Not in this stack yet). README.md has the
# routing tree and the gate test.

resource "grafana_folder" "security" {
  title = "arcforge-security"
  uid   = "arcforge-security"
}

# Critical: page now. Email always. With var.irm_enabled, also a post to
# the IRM integration (irm.tf), which pages Samuel's phone. The link comes
# from the integration resource and stays in the encrypted state, not git.
resource "grafana_contact_point" "samuel_critical" {
  name = "samuel-critical"

  email {
    addresses    = [var.samuel_email]
    single_email = true
    subject      = "[CRITICAL] {{ .CommonLabels.alertname }} {{ .CommonLabels.rule_description }}"
  }

  # The link lets anyone post alerts to the integration, so the plan shows
  # it as sensitive. Grafana sends IRM no "resolved" message: an open
  # page keeps escalating until Samuel acknowledges (irm.tf).
  dynamic "oncall" {
    for_each = range(local.irm)
    content {
      url                     = sensitive(grafana_oncall_integration.arcforge_critical[0].link)
      disable_resolve_message = true
    }
  }
}

# High and warning: email only. The subject names the alert's own
# severity, so a warning does not arrive marked high. No webhook and no
# GitHub token live here.
resource "grafana_contact_point" "samuel_high" {
  name = "samuel-high"

  email {
    addresses    = [var.samuel_email]
    single_email = true
    subject      = "[{{ if .CommonLabels.severity }}{{ .CommonLabels.severity }}{{ else }}high{{ end }}] {{ .CommonLabels.alertname }} {{ .CommonLabels.rule_description }}"
  }
}

# The notification tree for every rule in this stack (README.md, Routing
# tree): critical to samuel-critical, high to samuel-high, warning to
# samuel-high once a day. An alert with no severity label falls to the root
# route. Rules with rule-level routing (the Asserts rules) skip this tree.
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

  # Warning: a quiet daily email (series budget, swap, CPU and the like).
  # Grafana stores 24h as "1d", so the code says "1d" and plans stay clean.
  policy {
    matcher {
      label = "severity"
      match = "="
      value = "warning"
    }
    contact_point   = grafana_contact_point.samuel_high.name
    group_by        = ["alertname"]
    group_wait      = "5m"
    group_interval  = "1d"
    repeat_interval = "1d"
  }
}

locals {
  loki = "grafanacloud-logs"
  prom = "grafanacloud-prom"
  # Grafana Cloud's own usage numbers (series, bytes) for the bill.
  usage         = "grafanacloud-usage"
  spend_runbook = "https://github.com/arcforgelabs/platform/blob/main/tofu/grafana/README.md#grafana-cloud-spend"

  # Fields from each Wazuh alert line, as labels of the alert only (not of
  # the Loki stream).
  wazuh_fields = "json rule_id=\"rule.id\", rule_level=\"rule.level\", rule_description=\"rule.description\", agent_name=\"agent.name\""

  # Grafana groups Critical alerts by rule and host, not by description.
  # Keep this annotation identical across that group so IRM can render it
  # even when individual descriptions differ. Never infer approval here.
  wazuh_gateway_triage = {
    "100300" = "**Operator SSH sign-in — approval not verified.** Check the accepted SSH connection against the authorized request and gateway job receipt. An account, source address or nearby job is not proof."
    "100314" = "**Admin-access file changed — expected change not verified.** Compare the observed path, operation and available hashes with the reviewed diff and the job receipt. If the evidence is missing or differs, investigate before resolving."
  }
  wazuh_gateway_journal_guide = "https://github.com/arcforgelabs/platform/blob/main/docs/gateway-operator-route.md"
  wazuh_gateway_evidence = {
    for id in keys(local.wazuh_gateway_triage) : id => "https://arcforgelabs.grafana.net/explore?schemaVersion=1&panes=${replace(urlencode(jsonencode({
      wazuh = {
        datasource = local.loki
        queries = [{
          refId      = "A"
          datasource = { type = "loki", uid = local.loki }
          expr       = "{source=\"wazuh\"} | ${local.wazuh_fields} | rule_id=\"${id}\" | agent_name=\"prod-forge-gateway\""
          queryType  = "range"
        }]
        range = { from = "now-1h", to = "now" }
      }
    })), "+", "%20")}"
  }

  # The six live OpenBao hosts, from the Alloy push-token list. The
  # restore-drill host is not in var.alloy_hosts, so it never pages here.
  openbao_hosts = sort([for h in var.alloy_hosts : h if startswith(h, "prod-forge-openbao")])
  # Expected vector: one row per OpenBao host, value 1. "or on (host)"
  # keeps this row for a host whose up series has vanished, while a
  # measured 0 or 1 from the staleness check wins where the host reports.
  # Host names have no regex characters, so the alternation is exact.
  openbao_host_re  = join("|", local.openbao_hosts)
  openbao_expected = join(" or ", [for h in local.openbao_hosts : "label_replace(vector(1), \"host\", ${jsonencode(h)}, \"\", \"^$\")"])

  # name => [datasource, query, severity, for, no-data state, summary, fires when value is "gt" 0 or "lt" 1]
  security_rules = {
    "Wazuh critical event" = [
      local.loki,
      "sum by (rule_id, rule_description, agent_name) (count_over_time({source=\"wazuh\"} |= \"arcforge_critical\" | ${local.wazuh_fields} [5m]))",
      "critical", "0s", "OK",
      "Wazuh rule {{ $labels.rule_id }} on {{ $labels.agent_name }}: {{ $labels.rule_description }}",
      "gt",
      {
        triage = join("", [for id, instruction in local.wazuh_gateway_triage : format(
          "{{ if and (eq $labels.rule_id %q) (eq $labels.agent_name \"prod-forge-gateway\") }}%s [Open Wazuh evidence](%s). The link starts with the last hour; for an older page, use the five minutes before the alert fired. [Find the order and receipt](%s).{{ end }}",
          id, instruction, local.wazuh_gateway_evidence[id], local.wazuh_gateway_journal_guide,
        )])
      },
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
    # A failed scrape on a box that still reports: most often a scrape
    # over its sample limit (the cap on series per box in the security-agent
    # Alloy files), so that box sends no data for that job.
    "Alloy scrape failing" = [
      local.prom,
      "min by (host, job) (up{collector=\"alloy\"}) < bool 1",
      "high", "15m", "OK",
      "{{ $labels.host }}: Alloy job {{ $labels.job }} fails its scrape. Check its sample limit",
      "gt",
    ]
    # The gateway is the one control box: timed jobs, applies and builds stop
    # when it stops. On 17 Nov 2026 a Linode host fault stopped it for 40
    # minutes; Host silent fired after 15 and only sent an email. This rule
    # is critical after 5 minutes: a phone page once IRM is on (irm.tf).
    "Gateway silent" = [
      local.prom,
      "time() - max(last_over_time(timestamp(up{collector=\"alloy\",host=\"prod-forge-gateway\"})[1d:1m])) > 300",
      "critical", "0s", "OK",
      "prod-forge-gateway: no Alloy metrics for 5 minutes. Check the Linode console and tickets, then the recovery skill",
      "gt",
      { runbook = "https://github.com/arcforgelabs/platform/blob/main/.agents/skills/platform-gateway-recovery/SKILL.md" },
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
    # A box that is off pushes nothing, so up{job="openbao"} disappears
    # instead of going to 0 and "OpenBao down" has no row for it (24 Dec
    # 2026: the unseal box was off about 30 minutes and only "OpenBao
    # sealed" fired, on its return). Keep an expected row for each host, so
    # a missing series still pages and names the host. Five minutes, like
    # "Gateway silent", lets an ordinary reboot finish.
    "OpenBao host silent" = [
      local.prom,
      "((time() - max by (host) (last_over_time(timestamp(up{job=\"openbao\",collector=\"alloy\",host=~\"(${local.openbao_host_re})\"})[1d:1m])) > bool 300) or on (host) (${local.openbao_expected}))",
      "critical", "0s", "OK",
      "{{ $labels.host }}: no OpenBao metrics for 5 minutes: host off or Alloy down",
      "gt",
    ]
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
    # The production voters answer and are unsealed, but none is active:
    # no leader, so no secret is served (#1216, 14 Nov 2026). "OpenBao
    # down" and "OpenBao sealed" do not see this state. Unseal and drill
    # hosts are not voters, so they stay out of the sum.
    "OpenBao no active node" = [
      local.prom,
      "sum(max by (host) (vault_core_active{job=\"openbao\",collector=\"alloy\",host=~\"prod-forge-openbao(-[2-5])?\"}))",
      "critical", "2m", "OK",
      "Production OpenBao has no active node: no voter serves secrets",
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
    # Keep one result for each required stream even if its last series vanishes.
    # PromQL "or" prefers the measured 0 or 1. Never require a drill stream.
    "OpenBao snapshot old" = [
      local.prom,
      "(time() - max by (cluster) (label_replace(label_replace(openbao_snapshot_last_success_timestamp_seconds{collector=\"alloy\"}, \"cluster\", \"$1\", \"host\", \"(.*)\"), \"cluster\", \"$1\", \"host\", \"(prod-forge-openbao)(-[2-5])?\")) > bool 7200) or label_replace(vector(1), \"cluster\", \"prod-forge-openbao\", \"\", \"\") or label_replace(vector(1), \"cluster\", \"prod-forge-openbao-unseal\", \"\", \"\")",
      "high", "0s", "OK",
      "{{ $labels.cluster }}: OpenBao snapshot metric missing or last R2 upload over 2 hours ago",
      "gt",
    ]
    "Evidence archive stale" = [
      local.prom,
      "time() - max(wazuh_archive_last_success_timestamp{collector=\"alloy\"}) > bool 93600 or vector(1)",
      "high", "0s", "OK",
      "Wazuh archive timestamp missing or last reported R2 upload over 26 hours ago",
      "gt",
    ]
    # Grafana Cloud spend (17 Nov 2026: a US$90 metrics overage ran for 4
    # days behind a daily warning at 15,000 series). Pro includes 10,000
    # series, then US$6.50 per 1,000. grafanacloud_org_total_overage is the
    # month-to-date overage in US dollars over every product, from Grafana's
    # own usage feed. Grafana Cloud has no self-serve spend cap: these rules
    # and the Alloy sample limits (security-agent role) are the guard.
    # Spend is "look today", so high (email), never the phone: a month's
    # overage can persist after recovery. Keep live warnings separate so
    # a second surge can notify while the billed warning is still firing.
    # At one included point per minute, either measure can drive the bill.
    # Smooth scrape jitter and fail closed if either feed is missing.
    "Grafana Cloud live usage near allowance" = [
      local.usage,
      "clamp_max(((sum(grafanacloud_instance_active_series) > bool ${var.series_budget}) or vector(1)) + ((sum(avg_over_time(grafanacloud_instance_samples_per_second[15m])) * 60 > bool ${var.series_budget}) or vector(1)), 1)",
      "high", "15m", "OK",
      "Grafana Cloud active series or samples per minute above ${var.series_budget}, or live usage missing",
      "gt",
      { runbook = local.spend_runbook },
    ]
    "Grafana Cloud allowance exceeded" = [
      local.usage,
      "(max(grafanacloud_org_total_overage) > bool 0) or vector(1)",
      "high", "0s", "OK",
      "Grafana Cloud reports a monthly overage or the overage feed is missing",
      "gt",
      { runbook = local.spend_runbook },
    ]
    "Grafana Cloud series near allowance" = [
      local.usage,
      "max(grafanacloud_org_metrics_billable_series) > bool ${var.series_budget}",
      "high", "15m", "OK",
      "Grafana Cloud bills more than ${var.series_budget} metric series; the Pro plan includes 10,000",
      "gt",
      { runbook = local.spend_runbook },
    ]
    "Grafana Cloud overage growing" = [
      local.usage,
      "(max(grafanacloud_org_total_overage) > bool ${var.overage_warn_usd}) * (max(delta(grafanacloud_org_total_overage[6h])) > bool 1)",
      "high", "0s", "OK",
      "Grafana Cloud overage is above ${var.overage_warn_usd} US dollars this month and still grows",
      "gt",
      { runbook = local.spend_runbook },
    ]
    # Samuel's one exception (17 Nov 2026): a critical page when the month's
    # spend (plan plus overage) passes var.spend_page_usd. It pages once;
    # acknowledge it in IRM and it stays quiet until the month resets.
    "Grafana Cloud spend over limit" = [
      local.usage,
      "max(grafanacloud_org_total_overage) + ${var.plan_usd} > bool ${var.spend_page_usd}",
      "critical", "0s", "OK",
      "Grafana Cloud spend this month (plan and overage) is above ${var.spend_page_usd} US dollars",
      "gt",
      { runbook = local.spend_runbook },
    ]
  }
}

# One rule group per folder, all built the same way: query A, reduce B (last
# value), threshold C. A rule fires when B is above 0 ("gt") or below 1
# ("lt"). Keycloak's rules are in keycloak.tf, host health in health.tf,
# customer box stats in box.tf, the secret register in secrets.tf and the
# console database copy in console-backups.tf. An
# element 7, when a rule has one, adds annotations or replaces the runbook.
resource "grafana_rule_group" "group" {
  for_each = {
    security = { folder = grafana_folder.security.uid, rules = merge(local.security_rules, local.dns_rules, local.secret_rules) }
    keycloak = { folder = grafana_folder.keycloak.uid, rules = merge(local.keycloak_rules, local.public_signin_rules) }
    health   = { folder = grafana_folder.health.uid, rules = merge(local.health_rules, local.public_page_rules, local.console_backup_rules) }
    box      = { folder = grafana_folder.box.uid, rules = local.box_rules }
    fleet    = { folder = grafana_folder.box.uid, rules = local.fleet_rules }
  }

  name             = each.key
  folder_uid       = each.value.folder
  interval_seconds = 60

  dynamic "rule" {
    for_each = each.value.rules
    content {
      name           = rule.key
      uid            = contains(keys(local.alert_rule_uids), each.key) ? local.alert_rule_uids[each.key][rule.key] : null
      condition      = "C"
      for            = rule.value[3]
      no_data_state  = rule.value[4]
      exec_err_state = "Error"

      labels = {
        severity = rule.value[2]
        class    = each.key
      }
      annotations = merge({
        summary = rule.value[5]
        runbook = "https://github.com/arcforgelabs/platform/blob/main/ansible/roles/wazuh-manager/README.md"
      }, try(rule.value[7], {}))

      data {
        # Grafana sets query_type from the model; without it every plan
        # shows a change on each rule group (#1255).
        ref_id         = "A"
        datasource_uid = rule.value[0]
        query_type     = "instant"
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
