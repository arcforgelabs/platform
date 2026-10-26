# One Grafana Cloud token per host for Grafana Alloy (platform#185, step 5).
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

resource "grafana_cloud_access_policy_token" "alloy" {
  for_each = var.alloy_hosts

  region           = data.grafana_cloud_stack.this.region_slug
  access_policy_id = grafana_cloud_access_policy.alloy_push.policy_id
  name             = "alloy-${each.key}"
  display_name     = "Alloy on ${each.key}"
}

locals {
  alloy_env = {
    for h in var.alloy_hosts : h => join("\n", [
      "GRAFANA_PROM_URL=${data.grafana_cloud_stack.this.prometheus_remote_write_endpoint}",
      "GRAFANA_PROM_USER=${data.grafana_cloud_stack.this.prometheus_user_id}",
      "GRAFANA_LOKI_URL=${data.grafana_cloud_stack.this.logs_url}/loki/api/v1/push",
      "GRAFANA_LOKI_USER=${data.grafana_cloud_stack.this.logs_user_id}",
      "GRAFANA_TOKEN=${grafana_cloud_access_policy_token.alloy[h].token}",
      "",
    ])
  }
}
