# A box that stops sending data disappears from a range query. Keep the
# expected fleet in the query itself so no extra metrics need to be written.
locals {
  expected_boxes = sort(flatten([
    for k, c in local.customer_files : [
      for b, box in try(c.boxes, { (k) = {} }) : b
      if contains(keys(local.status_boxes), b) && try(box.archive, c.archive, null) == null
    ]
  ]))
  expected = join(" or ", [for b in local.expected_boxes :
    "label_replace(vector(1), \"box\", ${jsonencode(b)}, \"\", \"^$\")"
  ])
  # Display only. A stale deployment snapshot must never drive an alert.
  last_report    = "max by (box) (last_over_time(timestamp(up{collector=\"alloy-status\"})[1d:1m]))"
  missing_recent = "(time() - ${local.last_report} > bool 600)"
  missing_now    = local.expected == "" ? local.missing_recent : "${local.missing_recent} or on (box) (${local.expected})"

  fleet_status = "collector=\"alloy-status\",box=~\"$box\""
  fleet_stats  = "collector=\"alloy-box\",box=~\"$box\""
  fleet_panels = [
    ["Gateway checks", "0 means at least one check failed in the interval. 1 means all received checks passed. Gaps mean no checks arrived.", "short", "min by (box) (min_over_time(probe_success{${local.fleet_status}}[$__interval]))"],
    ["Minutes since last report", "Last report within 24 hours. See the missing report list for longer gaps.", "m", "(time() - max by (box) (last_over_time(timestamp(up{${local.fleet_status}})[1d:1m]))) / 60"],
    ["Memory used", "Percentage of total memory in use.", "percentunit", "max by (box) (1 - node_memory_MemAvailable_bytes{${local.fleet_stats}} / node_memory_MemTotal_bytes{${local.fleet_stats}})"],
    ["Disk used", "Percentage of the root disk in use.", "percentunit", "max by (box) (1 - node_filesystem_avail_bytes{${local.fleet_stats},mountpoint=\"/\"} / node_filesystem_size_bytes{${local.fleet_stats},mountpoint=\"/\"})"],
    ["Server load", "Average load over five minutes.", "short", "max by (box) (node_load5{${local.fleet_stats}})"],
    ["Failed model calls", "Errors over 15 minutes. Empty if no error counter exists.", "short", "sum by (box) (increase(openclaw_model_call_duration_ms_count{${local.fleet_stats},outcome=\"error\"}[15m]))"],
    ["Average queue wait", "Average over 15 minutes. Empty when there is no work.", "ms", "sum by (box) (rate(openclaw_queue_wait_ms_sum{${local.fleet_stats}}[15m])) / sum by (box) (rate(openclaw_queue_wait_ms_count{${local.fleet_stats}}[15m]))"],
    ["Checks received per minute", "Expect one check per minute. Falling below one can mean missed checks. Empty means no data.", "short", "max by (box) (count_over_time(probe_success{${local.fleet_status}}[$__interval])) * 60 / ($__interval_ms / 1000)"],
    ["Missing reports · fleet snapshot", "1 means no recent report. Includes the list at the last Grafana deployment. Confirm changes such as archives in the console before acting. Ignores the box filter.", "short", local.missing_now],
  ]
}

resource "grafana_dashboard" "fleet" {
  folder    = grafana_folder.box.uid
  overwrite = false
  config_json = jsonencode({
    uid           = "managed-box-health"
    title         = "Managed VPS health"
    schemaVersion = 42
    annotations = { list = [{
      builtIn    = 1
      datasource = { type = "grafana", uid = "-- Grafana --" }
      enable     = true
      hide       = true
      iconColor  = "rgba(0, 211, 255, 1)"
      name       = "Annotations & Alerts"
      type       = "dashboard"
    }] }
    editable             = true
    fiscalYearStartMonth = 0
    graphTooltip         = 0
    links                = []
    timepicker           = {}
    timezone             = ""
    weekStart            = ""
    tags                 = ["support"]
    refresh              = "5m"
    time                 = { from = "now-24h", to = "now" }
    templating = { list = [{
      name       = "box", label = "Box", type = "query", multi = true, includeAll = true, allValue = ".+"
      current    = { text = "All", value = "$__all" }
      datasource = { type = "prometheus", uid = local.prom }
      query      = "label_values(up{collector=\"alloy-status\"}, box)"
      options    = []
      refresh    = 2
    }] }
    panels = [for i, p in local.fleet_panels : {
      id          = i + 1
      type        = contains([1, 8], i) ? "stat" : "timeseries"
      title       = p[0]
      description = p[1]
      datasource  = { type = "prometheus", uid = local.prom }
      gridPos     = { x = 12 * (i % 2), y = 8 * floor(i / 2), w = 12, h = 8 }
      fieldConfig = { defaults = { unit = p[2], noValue = "Unknown" }, overrides = [] }
      targets     = [{ refId = "A", expr = p[3], interval = "1m", legendFormat = "{{box}}", instant = contains([1, 8], i), range = !contains([1, 8], i) }]
    }]
  })
}
