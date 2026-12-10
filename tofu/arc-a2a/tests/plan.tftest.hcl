# Plans the stack against a fake provider: no credential, no network. Run
# from tofu/arc-a2a:
#   tofu init -backend=false && tofu test

mock_provider "cloudflare" {}

variables {
  state_passphrase = "test-passphrase-that-is-long-enough-000"
}

run "retain_the_legacy_peer_policy" {
  command = plan

  assert {
    condition     = cloudflare_zero_trust_access_policy.peer.decision == "non_identity" && length(cloudflare_zero_trust_access_policy.peer.include) == 1
    error_message = "Access lets in only the one peer service token."
  }
}

run "peer_name_follows_upstream" {
  command = plan

  variables {
    peer = "Claude Threads"
  }

  expect_failures = [var.peer]
}

run "retain_the_legacy_xero_policy" {
  command = plan

  assert {
    condition     = cloudflare_zero_trust_access_policy.xero_callback.decision == "bypass" && length(cloudflare_zero_trust_access_policy.xero_callback.include) == 1
    error_message = "Keep the existing policy in state during the app-only retirement."
  }
}
