# Plans the stack against a fake provider: no credential, no network. Run
# from tofu/edge-logs:
#   tofu init -backend=false && tofu test
# It proves what the stack asks for, not that Cloudflare accepts it.

mock_provider "cloudflare" {
  mock_data "cloudflare_zone" {
    defaults = { zone_id = "0123456789abcdef0123456789abcdef" }
  }
  mock_resource "cloudflare_account_token" {
    defaults = { id = "fedcba9876543210fedcba9876543210", value = "fake-token-value" }
  }
}

override_data {
  target = data.cloudflare_account_api_token_permission_groups_list.r2_write
  values = { result = [{ id = "pg-r2-write", name = "Workers R2 Storage Bucket Item Write", category = "R2", is_selectable = true, scopes = ["com.cloudflare.edge.r2.bucket"] }] }
}

override_data {
  target = data.cloudflare_account_api_token_permission_groups_list.r2_read
  values = { result = [{ id = "pg-r2-read", name = "Workers R2 Storage Bucket Item Read", category = "R2", is_selectable = true, scopes = ["com.cloudflare.edge.r2.bucket"] }] }
}

variables {
  state_passphrase = "test-passphrase-that-is-long-enough-000"
}

run "bucket_and_lifecycle" {
  command = plan

  assert {
    condition     = cloudflare_r2_bucket.logs.name == "arcforge-edge-logs" && cloudflare_r2_bucket.logs.location == "oc"
    error_message = "One bucket, arcforge-edge-logs, in Oceania."
  }

  assert {
    condition     = cloudflare_r2_bucket_lifecycle.logs.rules[0].delete_objects_transition.condition.max_age == 30 * 86400 && cloudflare_r2_bucket_lifecycle.logs.rules[0].conditions.prefix == ""
    error_message = "R2 deletes every object after 30 days."
  }
}

run "three_jobs_one_prefix_each" {
  command = plan

  assert {
    condition     = toset(keys(cloudflare_logpush_job.edge)) == toset(["access_requests", "firewall_events", "http_requests"])
    error_message = "Three jobs: Access requests, firewall events, HTTP requests."
  }

  assert {
    condition     = alltrue([for k, j in cloudflare_logpush_job.edge : startswith(nonsensitive(j.destination_conf), "r2://arcforge-edge-logs/${k}/{DATE}?account-id=")])
    error_message = "Each job writes to its own prefix with a folder per day."
  }

  assert {
    condition     = alltrue([for j in cloudflare_logpush_job.edge : strcontains(nonsensitive(j.destination_conf), "access-key-id=fedcba9876543210fedcba9876543210&secret-access-key=${sha256("fake-token-value")}")])
    error_message = "The jobs use the push token's S3 key pair: token id and SHA-256 of its value."
  }

  assert {
    condition     = alltrue([for j in cloudflare_logpush_job.edge : j.output_options.output_type == "ndjson" && j.output_options.timestamp_format == "rfc3339"])
    error_message = "NDJSON with RFC 3339 times."
  }

  assert {
    condition     = cloudflare_logpush_job.edge["access_requests"].account_id != null && cloudflare_logpush_job.edge["firewall_events"].account_id != null && cloudflare_logpush_job.edge["http_requests"].zone_id == "0123456789abcdef0123456789abcdef" && cloudflare_logpush_job.edge["http_requests"].account_id == null
    error_message = "Access requests and firewall events are account jobs; HTTP requests is a zone job."
  }

  assert {
    condition     = cloudflare_logpush_job.edge["http_requests"].output_options.field_names == tolist(["EdgeStartTimestamp", "ClientIP", "ClientRequestHost", "ClientRequestPath", "ClientRequestMethod", "EdgeResponseStatus", "SecurityAction", "RayID"])
    error_message = "HTTP requests push only the fields Wazuh reads."
  }

  assert {
    condition     = cloudflare_logpush_job.edge["http_requests"].filter_attack_traffic == true && cloudflare_logpush_job.edge["firewall_events"].filter_attack_traffic == true
    error_message = "DDoS attack traffic is left out of the HTTP and firewall logs."
  }
}

run "push_token_is_write_only_on_the_bucket" {
  command = plan

  assert {
    condition     = cloudflare_account_token.push.policies[0].permission_groups[0].id == "pg-r2-write" && length(cloudflare_account_token.push.policies) == 1
    error_message = "The push token has one policy: object write."
  }

  assert {
    condition     = keys(jsondecode(cloudflare_account_token.push.policies[0].resources)) == ["com.cloudflare.edge.r2.bucket.fdc03af65091401927c0557d895df743_default_arcforge-edge-logs"]
    error_message = "The push token covers this bucket only."
  }

  assert {
    condition     = length(cloudflare_account_token.wazuh_read) == 0
    error_message = "No reader token until wazuh-1's address is given."
  }
}

run "wazuh_reader" {
  command = plan

  variables {
    wazuh_reader_cidrs = ["203.0.113.10/32"]
  }

  assert {
    condition     = cloudflare_account_token.wazuh_read[0].policies[0].permission_groups[0].id == "pg-r2-read"
    error_message = "The reader token can read and list only."
  }

  assert {
    condition     = cloudflare_account_token.wazuh_read[0].condition.request_ip.in == tolist(["203.0.113.10/32"])
    error_message = "The reader token works only from wazuh-1's address."
  }

  assert {
    condition     = keys(jsondecode(cloudflare_account_token.wazuh_read[0].policies[0].resources)) == ["com.cloudflare.edge.r2.bucket.fdc03af65091401927c0557d895df743_default_arcforge-edge-logs"]
    error_message = "The reader token covers this bucket only."
  }
}

run "push_off" {
  command = plan

  variables {
    enabled = false
  }

  assert {
    condition     = alltrue([for j in cloudflare_logpush_job.edge : j.enabled == false])
    error_message = "enabled = false stops every push."
  }
}

run "bad_cidr_is_refused" {
  command = plan

  variables {
    wazuh_reader_cidrs = ["wazuh-1"]
  }

  expect_failures = [var.wazuh_reader_cidrs]
}

run "long_retention_is_refused" {
  command = plan

  variables {
    retention_days = 365
  }

  expect_failures = [var.retention_days]
}
