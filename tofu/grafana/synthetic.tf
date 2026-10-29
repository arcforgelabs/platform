# Public sign-in check (refinement 6, platform#185): Grafana Cloud Synthetic
# Monitoring loads accounts.arcforge.au from its Sydney probe every minute,
# as a customer does. It sees a Cloudflare or tunnel failure that the probe
# inside the Keycloak box cannot see, and reads the public certificate.
#
# Off until the customer Keycloak is live (var.public_signin_check), so a box
# that is not built yet does not page. Turning Synthetic Monitoring on for the
# stack uses the same access policy token as the Alloy tokens.
#
# The DNS check (var.dns_check, on by default) asks a public resolver for
# arcforge.au's name servers every 5 minutes and fails when any answer is
# not one of Cloudflare's two (platform#203). A registrar change at VentraIP
# is not in Cloudflare's audit log, so this is its only alert path. DS and
# the validated-answer flag join after DNSSEC is on (#192).
#
# The public pages (var.public_pages) replace the blackbox HTTPS probes of the
# old prod-monitoring box (platform#155). Each loads every 5 minutes from
# Sydney. The customer control pages sit behind Cloudflare Access, so a pass
# means DNS, Cloudflare and Access answer, not that the customer gateway is up.
# That is all the old probe proved too. The gateway's own health comes from
# Alloy when the customer boxes are rebuilt (platform#215 step 5.2). Five
# minutes keeps all checks inside the free plan's monthly runs.

# Synthetic Monitoring refuses to install without traces:write on the
# publisher token (400 "publisher token missing required scopes").
resource "grafana_cloud_access_policy" "sm_publish" {
  count = local.sm_on ? 1 : 0

  region       = data.grafana_cloud_stack.this.region_slug
  name         = "synthetic-monitoring-publish"
  display_name = "Synthetic Monitoring publish (metrics, logs and traces write only)"
  scopes       = ["metrics:write", "logs:write", "traces:write", "stacks:read"]

  realm {
    type       = "stack"
    identifier = data.grafana_cloud_stack.this.id
  }
}

resource "grafana_cloud_access_policy_token" "sm_publish" {
  count = local.sm_on ? 1 : 0

  region           = data.grafana_cloud_stack.this.region_slug
  access_policy_id = grafana_cloud_access_policy.sm_publish[0].policy_id
  name             = "synthetic-monitoring-publish"
}

resource "grafana_synthetic_monitoring_installation" "this" {
  count = local.sm_on ? 1 : 0

  stack_id              = data.grafana_cloud_stack.this.id
  metrics_publisher_key = grafana_cloud_access_policy_token.sm_publish[0].token
}

provider "grafana" {
  alias           = "sm"
  sm_url          = one(grafana_synthetic_monitoring_installation.this[*].stack_sm_api_url)
  sm_access_token = one(grafana_synthetic_monitoring_installation.this[*].sm_access_token)
}

data "grafana_synthetic_monitoring_probes" "all" {
  count    = local.sm_on ? 1 : 0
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

resource "grafana_synthetic_monitoring_check" "nameservers" {
  count    = var.dns_check ? 1 : 0
  provider = grafana.sm

  job       = "arcforge-au-nameservers"
  target    = "arcforge.au"
  enabled   = true
  frequency = 300000
  timeout   = 10000
  probes    = [data.grafana_synthetic_monitoring_probes.all[0].probes["Sydney"]]
  labels = {
    service = "dns"
  }

  settings {
    dns {
      record_type   = "NS"
      server        = "8.8.8.8"
      port          = 53
      protocol      = "UDP"
      ip_version    = "V4"
      valid_r_codes = ["NOERROR"]
      validate_answer_rrs {
        # Every NS answer must be one of the allowed names.
        fail_if_not_matches_regexp = [
          "(?i)^arcforge\\.au\\.\\s+\\d+\\s+IN\\s+NS\\s+(${join("|", [for ns in var.arcforge_nameservers : replace(ns, ".", "\\.")])})\\.$",
        ]
      }
    }
  }
}

resource "grafana_synthetic_monitoring_check" "public_pages" {
  for_each = var.public_pages
  provider = grafana.sm

  job       = "page-${each.key}"
  target    = each.value
  enabled   = true
  frequency = 300000
  timeout   = 10000
  probes    = [data.grafana_synthetic_monitoring_probes.all[0].probes["Sydney"]]
  labels = {
    service = "public-page"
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
  sm_on = var.public_signin_check || var.dns_check || length(var.public_pages) > 0

  public_page_rules = length(var.public_pages) > 0 ? {
    "Public page down" = [
      local.prom,
      "min by (job, instance) (probe_success{job=~\"page-.*\"})",
      "high", "10m", "Alerting",
      "{{ $labels.instance }} does not load from Sydney (DNS, Cloudflare or the box behind it)",
      "lt",
    ]
    "Public page certificate ends soon" = [
      local.prom,
      "min by (job, instance) (probe_ssl_earliest_cert_expiry{job=~\"page-.*\"}) - time() < bool 1209600",
      "high", "0s", "OK",
      "The certificate of {{ $labels.instance }} ends in less than 14 days",
      "gt",
    ]
  } : {}

  dns_rules = var.dns_check ? {
    "arcforge.au name servers changed" = [
      local.prom,
      "min(probe_success{job=\"arcforge-au-nameservers\"})",
      "critical", "10m", "Alerting",
      "arcforge.au has a name server that is not Cloudflare's, or no answer: check VentraIP now (platform#203)",
      "lt",
    ]
  } : {}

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
