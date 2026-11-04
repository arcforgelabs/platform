# Owner proof of the destination contract: a missing stream, wrong endpoint,
# shared prefix or SIEM-token authentication must fail before any live apply.
# Mocked plan only; this does not prove delivery, permissions or retention.
mock_provider "tailscale" {}

variables {
  state_passphrase       = "synthetic-test-passphrase-at-least-32-characters"
  push_access_key_id     = "0123456789abcdef0123456789abcdef"
  push_secret_access_key = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
}

run "both_streams_to_private_r2" {
  command = plan

  assert {
    condition     = toset(keys(tailscale_logstream_configuration.logs)) == toset(["configuration", "network"])
    error_message = "Configuration and network flow logs must both have a destination."
  }

  assert {
    condition = alltrue([for kind, stream in tailscale_logstream_configuration.logs :
      stream.log_type == kind &&
      stream.destination_type == "s3" &&
      stream.url == "https://fdc03af65091401927c0557d895df743.r2.cloudflarestorage.com" &&
      stream.s3_bucket == "arcforge-tailnet-logs" &&
      stream.s3_region == "auto" &&
      stream.s3_key_prefix == "${kind}/" &&
      stream.s3_authentication_type == "accesskey" &&
      stream.s3_access_key_id == var.push_access_key_id &&
      stream.s3_secret_access_key == var.push_secret_access_key &&
      stream.compression_format == "none" &&
      stream.upload_period_minutes == 1
    ])
    error_message = "Both streams must use R2 S3 access keys, separate reader prefixes and uncompressed one-minute uploads."
  }
}

run "invalid_writer_credentials_rejected" {
  command = plan

  variables {
    push_access_key_id     = "not-an-r2-id"
    push_secret_access_key = "not-an-r2-secret"
  }

  expect_failures = [var.push_access_key_id, var.push_secret_access_key]
}
