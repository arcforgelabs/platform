# Host health for every box with Alloy (platform#155): the few rules from the
# old prod-monitoring Prometheus that still have a box to watch. Alloy's
# base.alloy sends node_* series with collector="alloy" and a host label, so
# these rules cover customer gateways once their Alloy reports, and
# prod-monitoring can go. The rules are built by the rule group in security.tf.
#
# A box that has never sent data makes no series, so no rule fires for it.
# "Host silent" (security folder) pages when a box that did report goes quiet.

resource "grafana_folder" "health" {
  title = "arcforge-health"
  uid   = "arcforge-health"
}

locals {
  node = "collector=\"alloy\""

  # Same shape as local.security_rules. Thresholds from the old
  # LowDiskSpaceCritical, HighMemoryUsageCritical, VeryHighCPULoad and
  # VPSCriticalSwapUsage rules (arcforgelabs/infrastructure,
  # configs/prometheus/alert_rules.yml).
  health_rules = {
    "Disk almost full" = [
      local.prom,
      "max by (host, mountpoint) (1 - node_filesystem_avail_bytes{${local.node},fstype!~\"tmpfs|overlay|squashfs\"} / node_filesystem_size_bytes{${local.node},fstype!~\"tmpfs|overlay|squashfs\"}) > bool 0.9",
      "high", "10m", "OK",
      "{{ $labels.host }}: {{ $labels.mountpoint }} is more than 90% full",
      "gt",
    ]
    "Memory almost full" = [
      local.prom,
      "max by (host) (1 - node_memory_MemAvailable_bytes{${local.node}} / node_memory_MemTotal_bytes{${local.node}}) > bool 0.95",
      "high", "10m", "OK",
      "{{ $labels.host }}: more than 95% of memory is in use",
      "gt",
    ]
    "Swap almost full" = [
      local.prom,
      "max by (host) ((1 - node_memory_SwapFree_bytes{${local.node}} / node_memory_SwapTotal_bytes{${local.node}}) and node_memory_SwapTotal_bytes{${local.node}} > 0) > bool 0.8",
      "warning", "15m", "OK",
      "{{ $labels.host }}: more than 80% of swap is in use",
      "gt",
    ]
    "CPU overload" = [
      local.prom,
      "max by (host) (node_load5{${local.node}}) / count by (host) (node_cpu_seconds_total{${local.node},mode=\"idle\"}) > bool 2",
      "warning", "15m", "OK",
      "{{ $labels.host }}: 5-minute load is more than twice the CPU count",
      "gt",
    ]
    # base.alloy lists the units to watch; a unit a box does not have makes
    # no series.
    "Service failed" = [
      local.prom,
      "max by (host, name) (node_systemd_unit_state{${local.node},state=\"failed\"})",
      "high", "5m", "OK",
      "{{ $labels.host }}: {{ $labels.name }} has failed",
      "gt",
    ]
  }
}
