# Edge logs for Wazuh (platform#191, #185). Cloudflare pushes three datasets
# into one R2 bucket; wazuh-1 reads them with its own read-only token. Grafana
# Cloud does not read the bucket.

data "cloudflare_zone" "site" {
  filter = {
    name = var.zone_name
  }
}

data "cloudflare_account_api_token_permission_groups_list" "r2_write" {
  account_id = var.account_id
  name       = "Workers R2 Storage Bucket Item Write"
}

data "cloudflare_account_api_token_permission_groups_list" "r2_read" {
  account_id = var.account_id
  name       = "Workers R2 Storage Bucket Item Read"
}

resource "cloudflare_r2_bucket" "logs" {
  account_id    = var.account_id
  name          = var.bucket_name
  location      = "oc"
  storage_class = "Standard"
}

# Logs are evidence for a short time only: Wazuh copies what it keeps.
resource "cloudflare_r2_bucket_lifecycle" "logs" {
  account_id  = var.account_id
  bucket_name = cloudflare_r2_bucket.logs.name

  rules = [{
    id         = "delete-after-${var.retention_days}-days"
    enabled    = true
    conditions = { prefix = "" }
    delete_objects_transition = {
      condition = { type = "Age", max_age = var.retention_days * 86400 }
    }
  }]
}

locals {
  bucket_resource = "com.cloudflare.edge.r2.bucket.${var.account_id}_default_${cloudflare_r2_bucket.logs.name}"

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
    http_requests = {
      scope  = "zone"
      fields = ["EdgeStartTimestamp", "ClientIP", "ClientRequestHost", "ClientRequestPath", "ClientRequestMethod", "EdgeResponseStatus", "SecurityAction", "RayID"]
    }
  }
}

# The push token: write to this bucket only. Its S3 key pair is the token id
# and the SHA-256 of the token value (Cloudflare R2, Authentication). It stays
# in the encrypted state and in Cloudflare's job settings.
resource "cloudflare_account_token" "push" {
  account_id = var.account_id
  name       = "${var.bucket_name}-push"

  policies = [{
    effect            = "allow"
    permission_groups = [{ id = one(data.cloudflare_account_api_token_permission_groups_list.r2_write.result).id }]
    resources         = jsonencode({ (local.bucket_resource) = "*" })
  }]
}

resource "cloudflare_logpush_job" "edge" {
  for_each = local.datasets

  account_id = each.value.scope == "account" ? var.account_id : null
  zone_id    = each.value.scope == "zone" ? data.cloudflare_zone.site.zone_id : null
  name       = "edge-${replace(each.key, "_", "-")}"
  dataset    = each.key
  enabled    = var.enabled

  # One prefix per dataset, one folder per day. R2 needs no ownership file.
  destination_conf = "r2://${cloudflare_r2_bucket.logs.name}/${each.key}/{DATE}?account-id=${var.account_id}&access-key-id=${cloudflare_account_token.push.id}&secret-access-key=${sha256(cloudflare_account_token.push.value)}"

  output_options = {
    output_type      = "ndjson"
    field_names      = each.value.fields
    timestamp_format = "rfc3339"
  }

  # DDoS floods are counted by Cloudflare already; leave them out of the bill.
  filter_attack_traffic = each.value.scope == "zone" || each.key == "firewall_events" ? true : null
}

# wazuh-1's reader: list and read this bucket only, from its own address only.
resource "cloudflare_account_token" "wazuh_read" {
  count = length(var.wazuh_reader_cidrs) > 0 ? 1 : 0

  account_id = var.account_id
  name       = "${var.bucket_name}-wazuh-read"

  policies = [{
    effect            = "allow"
    permission_groups = [{ id = one(data.cloudflare_account_api_token_permission_groups_list.r2_read.result).id }]
    resources         = jsonencode({ (local.bucket_resource) = "*" })
  }]

  condition = {
    request_ip = { in = var.wazuh_reader_cidrs }
  }
}
