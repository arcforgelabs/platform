# Edge logs for Wazuh (platform#191, #185, #203). Cloudflare pushes four
# datasets into one R2 bucket; wazuh-1 reads them with its own read-only
# token. Grafana Cloud does not read the bucket.

data "cloudflare_zone" "site" {
  filter = {
    name = var.zone_name
  }
}

locals {
  # Wazuh reads these fields only. Fewer fields cost less to push and store.
  datasets = {
    access_requests = {
      scope  = "account"
      fields = ["CreatedAt", "Action", "Allowed", "AppDomain", "AppUUID", "Connection", "Country", "Email", "IPAddress", "RayID", "UserUID"]
    }
    firewall_events = {
      # The account-scoped set covers every zone and adds ZoneName.
      scope  = "account"
      fields = ["Datetime", "Action", "ClientIP", "ClientCountry", "ClientRequestHost", "ClientRequestMethod", "ClientRequestPath", "RayID", "RuleID", "Source", "Description", "ZoneName"]
    }
    audit_logs_v2 = {
      # Every change in the account: DNS records, zone settings, tokens,
      # members. Wazuh alerts on DNS and zone changes (#203: whoever controls
      # the arcforge.au records can try a Google identity@ recovery).
      scope  = "account"
      fields = ["ActionTimestamp", "ActionType", "ActionDescription", "ActionResult", "ActorType", "ActorEmail", "ActorID", "ActorIPAddress", "ActorTokenDetails", "ActorContext", "AuditLogID", "ResourceProduct", "ResourceType", "ResourceScope", "ResourceID", "ResourceValue", "ZoneID", "ZoneName"]
    }
    http_requests = {
      scope  = "zone"
      fields = ["EdgeStartTimestamp", "ClientIP", "ClientRequestHost", "ClientRequestPath", "ClientRequestMethod", "EdgeResponseStatus", "SecurityAction", "RayID"]
    }
  }
}

resource "cloudflare_logpush_job" "edge" {
  for_each = local.datasets

  account_id = each.value.scope == "account" ? var.account_id : null
  zone_id    = each.value.scope == "zone" ? data.cloudflare_zone.site.zone_id : null
  name       = "edge-${replace(each.key, "_", "-")}"
  dataset    = each.key
  enabled    = var.enabled

  # One prefix per dataset, one folder per day. R2 needs no ownership file.
  # The key pair is the arcforge-edge-logs-push token (README.md, Keys).
  destination_conf = "r2://${var.bucket_name}/${each.key}/{DATE}?account-id=${var.account_id}&access-key-id=${var.push_access_key_id}&secret-access-key=${var.push_secret_access_key}"

  output_options = {
    output_type      = "ndjson"
    field_names      = each.value.fields
    timestamp_format = "rfc3339"
  }

  # DDoS floods are counted by Cloudflare already; leave them out of the bill.
  filter_attack_traffic = each.value.scope == "zone" || each.key == "firewall_events" ? true : null
}
