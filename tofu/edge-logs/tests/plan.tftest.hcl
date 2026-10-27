# Plans the stack against a fake provider: no credential, no network. Run
# from tofu/edge-logs:
#   tofu init -backend=false && tofu test
# It proves what the stack asks for, not that Cloudflare accepts it.

mock_provider "cloudflare" {
  mock_data "cloudflare_zone" {
    defaults = { zone_id = "0123456789abcdef0123456789abcdef" }
  }
}

variables {
  state_passphrase       = "test-passphrase-that-is-long-enough-000"
  push_access_key_id     = "fedcba9876543210fedcba9876543210"
  push_secret_access_key = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
}

run "four_jobs_one_prefix_each" {
  command = plan

  assert {
    condition     = toset(keys(cloudflare_logpush_job.edge)) == toset(["access_requests", "audit_logs_v2", "firewall_events", "http_requests"])
    error_message = "Four jobs: Access requests, audit logs, firewall events, HTTP requests."
  }

  assert {
    condition     = alltrue([for k, j in cloudflare_logpush_job.edge : startswith(nonsensitive(j.destination_conf), "r2://arcforge-edge-logs/${k}/{DATE}?account-id=fdc03af65091401927c0557d895df743&")])
    error_message = "Each job writes to its own prefix in arcforge-edge-logs, with a folder per day."
  }

  assert {
    condition     = alltrue([for j in cloudflare_logpush_job.edge : endswith(nonsensitive(j.destination_conf), "access-key-id=fedcba9876543210fedcba9876543210&secret-access-key=0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef")])
    error_message = "The jobs use the push key pair from the stack inputs, not a token made here."
  }

  assert {
    condition     = alltrue([for j in cloudflare_logpush_job.edge : j.output_options.output_type == "ndjson" && j.output_options.timestamp_format == "rfc3339"])
    error_message = "NDJSON with RFC 3339 times."
  }

  assert {
    condition     = alltrue([for k in ["access_requests", "audit_logs_v2", "firewall_events"] : cloudflare_logpush_job.edge[k].account_id == "fdc03af65091401927c0557d895df743" && cloudflare_logpush_job.edge[k].zone_id == null]) && cloudflare_logpush_job.edge["http_requests"].zone_id == "0123456789abcdef0123456789abcdef" && cloudflare_logpush_job.edge["http_requests"].account_id == null
    error_message = "Access requests, audit logs and firewall events are account jobs; HTTP requests is a zone job."
  }

  assert {
    condition     = cloudflare_logpush_job.edge["http_requests"].output_options.field_names == tolist(["EdgeStartTimestamp", "ClientIP", "ClientRequestHost", "ClientRequestPath", "ClientRequestMethod", "EdgeResponseStatus", "SecurityAction", "RayID"])
    error_message = "HTTP requests push only the fields Wazuh reads."
  }

  assert {
    condition     = alltrue([for f in ["ActorEmail", "ActorIPAddress", "ActorTokenDetails", "ResourceProduct", "ResourceType", "ResourceValue", "ZoneName"] : contains(cloudflare_logpush_job.edge["audit_logs_v2"].output_options.field_names, f)])
    error_message = "Audit logs carry who changed what, from where, with which token, and the new value."
  }

  assert {
    condition     = cloudflare_logpush_job.edge["http_requests"].filter_attack_traffic == true && cloudflare_logpush_job.edge["firewall_events"].filter_attack_traffic == true
    error_message = "DDoS attack traffic is left out of the HTTP and firewall logs."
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

run "bad_key_id_is_refused" {
  command = plan

  variables {
    push_access_key_id = "not-a-token-id"
  }

  expect_failures = [var.push_access_key_id]
}
