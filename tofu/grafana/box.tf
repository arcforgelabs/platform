# Box stats support alerts for managed customer boxes (#1543,
# docs/handover/box-telemetry.md section 5). The series come from
# security-agent files/alloy/status.alloy (collector="alloy-status") and
# box-stats.alloy (collector="alloy-box"), each with the opaque box id. A
# rule names the box id only and never shows customer content.
#
# Every rule is high or warning: email through the notification tree in
# security.tf, never the phone (Samuel's rule: no customer data on a lock
# screen, no phone page for customer boxes). The rule group is in
# security.tf. "Work stuck" and "Memory pressure" use first limits; set them
# again after one week of real data.

resource "grafana_folder" "box" {
  title = "arcforge-box"
  uid   = "arcforge-box"
}

locals {
  box     = "collector=\"alloy-box\""
  box_doc = "https://github.com/arcforgelabs/platform/blob/main/docs/handover/box-telemetry.md"

  # Keep the existing ten-minute alarm. Look back at reports instead of
  # holding a pending alert for a day, so a short gap cannot reset the clock.
  # The users job can take two hours. Allow ten minutes for its next tick.
  inventory_source = "host=\"prod-forge-gateway\",job=\"integrations/unix\""
  inventory_age    = "time() - max(arcforge_box_inventory_timestamp_seconds{${local.inventory_source}})"
  # Ultra was deleted before the inventory was reconciled (#2222).
  # Remove this exception before reusing the ID or restoring the VPS.
  expected_metric = "arcforge_box_expected{${local.inventory_source},box!=\"c235hc\"}"
  # Require membership now and before the two-hour provisioning grace period.
  expected_live = "(max by (box) (${local.expected_metric} == 1) and on (box) present_over_time(${local.expected_metric}[2h] offset 2h) and on () ((${local.inventory_age}) >= 0 and (${local.inventory_age}) < 7800))"
  fleet_rules = {
    "Box offline for a day" = [
      local.prom,
      "(${local.expected_live} unless on (box) present_over_time(up{collector=\"alloy-status\"}[23h45m])) or on (box) (0 * ${local.expected_live})",
      "high", "5m", "OK",
      "Box {{ $labels.box }} is expected but has no report in the past 23h45m. Check its lifecycle and monitoring.",
      "gt",
      { runbook = local.box_doc },
    ]
    "Box inventory stale" = [
      local.prom,
      "((${local.inventory_age}) >= bool 7800) + ((${local.inventory_age}) < bool 0) or max(absent(arcforge_box_inventory_timestamp_seconds{${local.inventory_source}}))",
      "warning", "5m", "Alerting",
      "The gateway is not refreshing the box inventory. Check the sync timer and host scrape before acting on missing boxes.",
      "gt",
      { runbook = local.box_doc },
    ]
  }

  # Same shape as local.security_rules.
  box_rules = {
    # A box that reported in the last day and has gone quiet. A box that never
    # reported makes no series, so no rule fires for it.
    "Box silent" = [
      local.prom,
      "time() - max by (box) (last_over_time(timestamp(up{collector=\"alloy-status\"})[1d:1m])) > bool 600",
      "high", "0s", "OK",
      "Box {{ $labels.box }}: no data for 10 minutes. Alloy or the box is down",
      "gt",
      { runbook = local.box_doc },
    ]
    # More than 1 in 5 model calls failed in 15 minutes, with at least 5 calls.
    "Box model calls failing" = [
      local.prom,
      "(sum by (box) (increase(openclaw_model_call_duration_ms_count{${local.box},outcome=\"error\"}[15m])) / sum by (box) (increase(openclaw_model_call_duration_ms_count{${local.box}}[15m])) > bool 0.2) * (sum by (box) (increase(openclaw_model_call_duration_ms_count{${local.box}}[15m])) >= bool 5)",
      "high", "15m", "OK",
      "Box {{ $labels.box }}: more than 1 in 5 model calls fail",
      "gt",
      { runbook = local.box_doc },
    ]
    # A stuck session, or work that waits more than 2 minutes on average, or
    # an event loop that stalls more than 2 seconds on average.
    "Box work stuck" = [
      local.prom,
      "max by (box) (label_replace(sum by (box) (increase(openclaw_session_stuck{${local.box}}[15m])) > bool 0, \"k\", \"stuck\", \"\", \"\") or label_replace(sum by (box) (rate(openclaw_queue_wait_ms_sum{${local.box}}[15m])) / sum by (box) (rate(openclaw_queue_wait_ms_count{${local.box}}[15m])) > bool 120000, \"k\", \"queue\", \"\", \"\") or label_replace(sum by (box) (rate(openclaw_gateway_event_loop_delay_max_ms_sum{${local.box}}[15m])) / sum by (box) (rate(openclaw_gateway_event_loop_delay_max_ms_count{${local.box}}[15m])) > bool 2000, \"k\", \"loop\", \"\", \"\"))",
      "high", "15m", "OK",
      "Box {{ $labels.box }}: work is stuck (a stuck session, a long queue wait or a slow event loop)",
      "gt",
      { runbook = local.box_doc },
    ]
    # OpenClaw's own memory pressure event, or host memory above 95%.
    "Box memory pressure" = [
      local.prom,
      "max by (box) (label_replace(sum by (box) (increase(openclaw_memory_pressure{${local.box}}[15m])) > bool 0, \"k\", \"gateway\", \"\", \"\") or label_replace(max by (box) (1 - node_memory_MemAvailable_bytes{${local.box}} / node_memory_MemTotal_bytes{${local.box}}) > bool 0.95, \"k\", \"host\", \"\", \"\"))",
      "high", "10m", "OK",
      "Box {{ $labels.box }}: memory pressure on the Gateway or the host",
      "gt",
      { runbook = local.box_doc },
    ]
    "Box disk almost full" = [
      local.prom,
      "max by (box) (1 - node_filesystem_avail_bytes{${local.box},mountpoint=\"/\"} / node_filesystem_size_bytes{${local.box},mountpoint=\"/\"}) > bool 0.9",
      "high", "10m", "OK",
      "Box {{ $labels.box }}: the root disk is more than 90% full",
      "gt",
      { runbook = local.box_doc },
    ]
    # box-stats.alloy can send at most 31 series a box; 50 means its closed
    # list changed. The limit in the handover is 150 plugin series; this is
    # the tighter guard the measured list allows.
    "Box series over budget" = [
      local.prom,
      "count by (box) ({${local.box}}) > bool 50",
      "warning", "15m", "OK",
      "Box {{ $labels.box }}: sends more than 50 box stats series. Check box-stats.alloy",
      "gt",
      { runbook = local.spend_runbook },
    ]
  }
}
