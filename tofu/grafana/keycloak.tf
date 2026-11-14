# Keycloak boxes (platform#185; the standard check set is in #185 comment
# 6415054012): prod-staff-keycloak (staff sign-in) and prod-keycloak
# (customer sign-in). Alloy on each box scrapes Keycloak's management port and
# probes readiness and the certificate (ansible/roles/security-agent,
# files/alloy/keycloak.alloy). Wazuh watches the sign-in and admin events
# (arcforge_keycloak.xml); those pages come through "Wazuh critical event" in
# the security folder. Here: what metrics show. The rules are built by the
# rule group in security.tf.
#
# A box that has never sent data makes no series, so no rule fires for a box
# that is not built yet. "Host silent" (security folder) pages when a box that
# did report goes quiet.

resource "grafana_folder" "keycloak" {
  title = "arcforge-keycloak"
  uid   = "arcforge-keycloak"
}

locals {
  kc      = "job=\"keycloak/keycloak-metrics\",collector=\"alloy\""
  kc_host = "collector=\"alloy\",role=~\".*keycloak.*\""

  # The customer box carries the public sign-in; some checks are for it only.
  customer = "host!~\".*staff.*\""

  # Same shape as local.security_rules.
  keycloak_rules = {
    "Keycloak down" = [
      local.prom,
      "max by (host) (up{${local.kc}})",
      "critical", "5m", "OK",
      "{{ $labels.host }}: Keycloak's management port does not answer",
      "lt",
    ]
    "Keycloak not ready" = [
      local.prom,
      "max by (host) (probe_success{probe=\"ready\",collector=\"alloy\"})",
      "critical", "3m", "OK",
      "{{ $labels.host }}: /health/ready fails (Keycloak or its database)",
      "lt",
    ]
    "Keycloak server errors (staff)" = [
      local.prom,
      "sum by (host) (increase(http_server_requests_seconds_count{${local.kc},host=~\".*staff.*\",outcome=\"SERVER_ERROR\",uri=~\"/realms/.*\"}[10m]))",
      "high", "0s", "OK",
      "{{ $labels.host }}: Keycloak sign-in pages answered with server errors",
      "gt",
    ]
    "Keycloak server error rate" = [
      local.prom,
      "sum by (host) (rate(http_server_requests_seconds_count{${local.kc},${local.customer},outcome=\"SERVER_ERROR\",uri=~\"/realms/.*\"}[10m])) / sum by (host) (rate(http_server_requests_seconds_count{${local.kc},${local.customer},uri=~\"/realms/.*\"}[10m])) > bool 0.001",
      "high", "10m", "OK",
      "{{ $labels.host }}: more than 0.1% of sign-in requests end in a server error",
      "gt",
    ]
    # http-metrics-slos=250 gives the 250 ms bucket. More than 5% of sign-in
    # requests slower than that is the same as a 95th percentile over 250 ms.
    "Keycloak slow sign-in" = [
      local.prom,
      "1 - sum by (host) (rate(http_server_requests_seconds_bucket{${local.kc},${local.customer},uri=~\"/realms/.*/protocol/.*/(auth|token)|/realms/.*/login-actions/.*\",le=\"0.25\"}[5m])) / sum by (host) (rate(http_server_requests_seconds_count{${local.kc},${local.customer},uri=~\"/realms/.*/protocol/.*/(auth|token)|/realms/.*/login-actions/.*\"}[5m])) > bool 0.05",
      "warning", "10m", "OK",
      "{{ $labels.host }}: sign-in is slow (95th percentile over 250 ms)",
      "gt",
    ]
    "Keycloak failed sign-in spike" = [
      local.prom,
      "sum by (host, realm) (increase(keycloak_user_events_total{${local.kc},event=\"login\",error!=\"\"}[10m])) > bool 20",
      "high", "0s", "OK",
      "{{ $labels.host }}: more than 20 failed sign-ins in 10 minutes in realm {{ $labels.realm }}",
      "gt",
    ]
    "Keycloak certificate ends soon" = [
      local.prom,
      "min by (host) (probe_ssl_earliest_cert_expiry{probe=\"cert\",collector=\"alloy\"}) - time() < bool 1209600",
      "high", "0s", "OK",
      "{{ $labels.host }}: the sign-in certificate ends in less than 14 days",
      "gt",
    ]
    # Live data after garbage collection: the heap Keycloak cannot free.
    "Keycloak heap full" = [
      local.prom,
      "max by (host) (jvm_gc_live_data_size_bytes{${local.kc}} / jvm_gc_max_data_size_bytes{${local.kc}}) > bool 0.9",
      "high", "10m", "OK",
      "{{ $labels.host }}: Keycloak's heap is over 90% full after garbage collection",
      "gt",
    ]
    "Keycloak database pool waits" = [
      local.prom,
      "max by (host) (agroal_awaiting_count{${local.kc},${local.customer}})",
      "high", "5m", "OK",
      "{{ $labels.host }}: sign-in requests wait for a database connection",
      "gt",
    ]
    # The staff box runs PostgreSQL as a unit. On the customer box it is a
    # container, and "Keycloak not ready" covers it.
    "Keycloak database stopped" = [
      local.prom,
      "min by (host, name) (node_systemd_unit_state{${local.kc_host},name=~\"postgresql@.+\",state=\"active\"})",
      "critical", "2m", "OK",
      "{{ $labels.host }}: {{ $labels.name }} is not running",
      "lt",
    ]
    "Keycloak box service stopped" = [
      local.prom,
      "min by (host, name) (node_systemd_unit_state{${local.kc_host},name=~\"(keycloak|tailscaled|wazuh-agent|docker)[.]service\",state=\"active\"})",
      "high", "3m", "OK",
      "{{ $labels.host }}: {{ $labels.name }} is not running",
      "lt",
    ]
    "Keycloak backup old" = [
      local.prom,
      "time() - max by (host) (keycloak_backup_last_success_timestamp_seconds{collector=\"alloy\"}) > bool 93600",
      "high", "0s", "OK",
      "{{ $labels.host }}: no Keycloak database backup in 26 hours",
      "gt",
    ]
    "Keycloak box memory" = [
      local.prom,
      "max by (host) (1 - node_memory_MemAvailable_bytes{${local.kc_host}} / node_memory_MemTotal_bytes{${local.kc_host}}) > bool 0.9",
      "warning", "10m", "OK",
      "{{ $labels.host }}: memory is over 90% used",
      "gt",
    ]
    "Keycloak box disk" = [
      local.prom,
      "max by (host, mountpoint) (1 - node_filesystem_avail_bytes{${local.kc_host},fstype!~\"tmpfs|overlay|squashfs\"} / node_filesystem_size_bytes{${local.kc_host},fstype!~\"tmpfs|overlay|squashfs\"}) > bool 0.85",
      "warning", "10m", "OK",
      "{{ $labels.host }}: {{ $labels.mountpoint }} is over 85% full",
      "gt",
    ]
    "Keycloak box processor" = [
      local.prom,
      "1 - avg by (host) (rate(node_cpu_seconds_total{${local.kc_host},mode=\"idle\"}[5m])) > bool 0.9",
      "warning", "15m", "OK",
      "{{ $labels.host }}: the processor is over 90% busy",
      "gt",
    ]
    "Keycloak box out of memory kill" = [
      local.prom,
      "sum by (host) (increase(node_vmstat_oom_kill{${local.kc_host}}[15m]))",
      "warning", "0s", "OK",
      "{{ $labels.host }}: the kernel stopped a process for lack of memory",
      "gt",
    ]
  }
}

# Event log stopped: Keycloak counts sign-ins (metrics) but no event line
# reaches Loki, so Wazuh is blind too. The customer box only: the staff box
# has no per-event metrics. Two queries, so not in the shared group.
resource "grafana_rule_group" "keycloak_event_log" {
  name             = "keycloak-event-log"
  folder_uid       = grafana_folder.keycloak.uid
  interval_seconds = 300

  rule {
    name           = "Keycloak event log stopped"
    condition      = "D"
    for            = "0s"
    no_data_state  = "OK"
    exec_err_state = "Error"

    labels = {
      severity = "high"
      class    = "keycloak"
    }
    annotations = {
      summary = "Keycloak counted sign-ins in the last hour, but no event line reached Loki: the event log or its path is broken"
      runbook = "https://github.com/arcforgelabs/platform/blob/main/ansible/roles/wazuh-manager/README.md"
    }

    data {
      ref_id         = "A"
      datasource_uid = local.prom
      query_type     = "instant"
      relative_time_range {
        from = 3600
        to   = 0
      }
      model = jsonencode({
        refId     = "A"
        expr      = "sum(increase(keycloak_user_events_total{${local.kc},${local.customer}}[1h]))"
        queryType = "instant"
        instant   = true
      })
    }

    data {
      ref_id         = "B"
      datasource_uid = local.loki
      query_type     = "instant"
      relative_time_range {
        from = 3600
        to   = 0
      }
      model = jsonencode({
        refId     = "B"
        expr      = "sum(count_over_time({source=\"keycloak\",${local.customer}} |= \"org.keycloak.events\" [1h])) or vector(0)"
        queryType = "instant"
        instant   = true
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
        type       = "reduce"
        expression = "A"
        reducer    = "last"
      })
    }

    data {
      ref_id         = "D"
      datasource_uid = "__expr__"
      relative_time_range {
        from = 0
        to   = 0
      }
      model = jsonencode({
        refId      = "D"
        type       = "math"
        expression = "$C > 5 && $B < 1"
      })
    }
  }
}

# Keycloak's own dashboards (github.com/keycloak/keycloak-grafana-dashboard,
# Apache 2.0, commit f819507, 18 Mar 2026), unchanged but for the data source.
# Alloy gives the metrics the Kubernetes-style labels they select on. The
# processor panels read Kubernetes metrics and stay empty here.
resource "grafana_dashboard" "keycloak" {
  for_each = toset(["keycloak-troubleshooting-dashboard", "keycloak-capacity-planning-dashboard"])

  folder      = grafana_folder.keycloak.uid
  config_json = replace(file("${path.module}/dashboards/${each.key}.json"), "$${DS_PROMETHEUS}", local.prom)
  overwrite   = true
}
