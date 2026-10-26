# Public sign-in check (refinement 6, platform#185): Grafana Cloud Synthetic
# Monitoring loads accounts.arcforge.au from its Sydney probe every minute,
# as a customer does. It sees a Cloudflare or tunnel failure that the probe
# inside the Keycloak box cannot see, and reads the public certificate.
#
# Off until the customer Keycloak is live (var.public_signin_check), so a box
# that is not built yet does not page. Turning Synthetic Monitoring on for the
# stack uses the same access policy token as the Alloy tokens.

resource "grafana_cloud_access_policy" "sm_publish" {
  count = var.public_signin_check ? 1 : 0

  region       = data.grafana_cloud_stack.this.region_slug
  name         = "synthetic-monitoring-publish"
  display_name = "Synthetic Monitoring publish (metrics and logs write only)"
  scopes       = ["metrics:write", "logs:write", "stacks:read"]

  realm {
    type       = "stack"
    identifier = data.grafana_cloud_stack.this.id
  }
}

resource "grafana_cloud_access_policy_token" "sm_publish" {
  count = var.public_signin_check ? 1 : 0

  region           = data.grafana_cloud_stack.this.region_slug
  access_policy_id = grafana_cloud_access_policy.sm_publish[0].policy_id
  name             = "synthetic-monitoring-publish"
}

resource "grafana_synthetic_monitoring_installation" "this" {
  count = var.public_signin_check ? 1 : 0

  stack_id              = data.grafana_cloud_stack.this.id
  metrics_publisher_key = grafana_cloud_access_policy_token.sm_publish[0].token
}

provider "grafana" {
  alias           = "sm"
  sm_url          = one(grafana_synthetic_monitoring_installation.this[*].stack_sm_api_url)
  sm_access_token = one(grafana_synthetic_monitoring_installation.this[*].sm_access_token)
}

data "grafana_synthetic_monitoring_probes" "all" {
  count    = var.public_signin_check ? 1 : 0
  provider = grafana.sm

  depends_on = [grafana_synthetic_monitoring_installation.this]
}

resource "grafana_synthetic_monitoring_check" "accounts" {
  count    = var.public_signin_check ? 1 : 0
  provider = grafana.sm

  job       = "accounts-sign-in"
  target    = "https://accounts.arcforge.au/realms/arcforge/.well-known/openid-configuration"
  enabled   = true
  frequency = 60000
  timeout   = 10000
  probes    = [data.grafana_synthetic_monitoring_probes.all[0].probes["Sydney"]]
  labels = {
    service = "keycloak"
  }

  settings {
    http {
      method             = "GET"
      ip_version         = "V4"
      valid_status_codes = [200]
      fail_if_not_ssl    = true
    }
  }
}

locals {
  # Joins local.keycloak_rules (keycloak.tf) only when the check exists.
  public_signin_rules = var.public_signin_check ? {
    "Public sign-in page down" = [
      local.prom,
      "min(probe_success{job=\"accounts-sign-in\"})",
      "critical", "3m", "Alerting",
      "accounts.arcforge.au does not load from Sydney (Cloudflare, the tunnel or Keycloak)",
      "lt",
    ]
    "Public sign-in certificate ends soon" = [
      local.prom,
      "min(probe_ssl_earliest_cert_expiry{job=\"accounts-sign-in\"}) - time() < bool 1209600",
      "high", "0s", "OK",
      "The public certificate of accounts.arcforge.au ends in less than 14 days",
      "gt",
    ]
  } : {}
}
