# One Grafana Cloud token per host for Grafana Alloy (step 5).
# The access policy may only write metrics and logs to this stack: a leaked
# token cannot read anything or touch alerting. The security-agent Ansible role
# moves each host's env file from this stack's output to that host.

data "grafana_cloud_stack" "this" {
  slug = var.stack_slug
}

resource "grafana_cloud_access_policy" "alloy_push" {
  region       = data.grafana_cloud_stack.this.region_slug
  name         = "alloy-push"
  display_name = "Alloy push (metrics and logs write only)"
  scopes       = ["metrics:write", "logs:write"]

  realm {
    type       = "stack"
    identifier = data.grafana_cloud_stack.this.id
  }
}

# Every managed customer box gets a push token too, for status.alloy only
# (Samuel's step 10 yes, 23 Nov 2026); box_status: false in its customer
# file (customers/README.md) leaves a box out.
locals {
  customer_files = {
    for f in fileset(var.customers_dir, "*.yaml") :
    trimsuffix(f, ".yaml") => yamldecode(file("${var.customers_dir}/${f}"))
  }
  status_boxes = merge([
    for k, c in local.customer_files : {
      for b, box in try(c.boxes, { (k) = {} }) :
      b => "prod-gw-${b}-${try(box.instance, c.instance, "01")}"
      if try(box.box_status, c.box_status, true) == true
    }
  ]...)
  push_hosts = setunion(var.alloy_hosts, values(local.status_boxes))
}

resource "grafana_cloud_access_policy_token" "alloy" {
  for_each = local.push_hosts

  region           = data.grafana_cloud_stack.this.region_slug
  access_policy_id = grafana_cloud_access_policy.alloy_push.policy_id
  name             = "alloy-${each.key}"
  display_name     = "Alloy on ${each.key}"
}

locals {
  alloy_env = {
    for h in local.push_hosts : h => join("\n", [
      "GRAFANA_PROM_URL=${data.grafana_cloud_stack.this.prometheus_remote_write_endpoint}",
      "GRAFANA_PROM_USER=${data.grafana_cloud_stack.this.prometheus_user_id}",
      "GRAFANA_LOKI_URL=${data.grafana_cloud_stack.this.logs_url}/loki/api/v1/push",
      "GRAFANA_LOKI_USER=${data.grafana_cloud_stack.this.logs_user_id}",
      "GRAFANA_TOKEN=${grafana_cloud_access_policy_token.alloy[h].token}",
      "",
    ])
  }
}

# The console's online light reads the status series with this token
# (ui/worker/box-status.ts). Read only, and only the series status.alloy
# sends: the label policy hides our own hosts and every other series.
resource "grafana_cloud_access_policy" "box_status_read" {
  region       = data.grafana_cloud_stack.this.region_slug
  name         = "box-status-read"
  display_name = "Console box status (metrics read, status series only)"
  scopes       = ["metrics:read"]

  realm {
    type       = "stack"
    identifier = data.grafana_cloud_stack.this.id

    label_policy {
      selector = "{collector=\"alloy-status\"}"
    }
  }
}

resource "grafana_cloud_access_policy_token" "box_status_read" {
  region           = data.grafana_cloud_stack.this.region_slug
  access_policy_id = grafana_cloud_access_policy.box_status_read.policy_id
  name             = "box-status-read"
  display_name     = "Console box status read"
}
