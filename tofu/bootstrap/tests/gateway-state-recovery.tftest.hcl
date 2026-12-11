mock_provider "cloudflare" {}

variables {
  state_passphrase = "synthetic-offline-passphrase-at-least-32-characters"
}

run "gateway_recovery_archive_covers_both_object_types" {
  command = plan

  assert {
    condition     = cloudflare_r2_bucket.gateway_state_recovery.name == "arcforge-platform-gateway-state-recovery" && cloudflare_r2_bucket.gateway_state_recovery.name != cloudflare_r2_bucket.state["prod-forge-gateway"].name
    error_message = "Recovery copies must land in the dedicated archive bucket."
  }

  assert {
    condition     = cloudflare_r2_bucket_lock.gateway_state_recovery.bucket_name == cloudflare_r2_bucket.gateway_state_recovery.name
    error_message = "The lock must cover the dedicated archive."
  }

  assert {
    condition     = length(cloudflare_r2_bucket_lock.gateway_state_recovery.rules) == 1 && alltrue([for rule in cloudflare_r2_bucket_lock.gateway_state_recovery.rules : rule.enabled && rule.prefix == "" && rule.condition.type == "Age" && rule.condition.max_age_seconds == 34560000])
    error_message = "A whole-bucket rule must protect state copies and receipts for 400 days."
  }
}
