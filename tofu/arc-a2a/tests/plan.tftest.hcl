# Plans the stack against a fake provider: no credential, no network. Run
# from tofu/arc-a2a:
#   tofu init -backend=false && tofu test

mock_provider "cloudflare" {}

variables {
  state_passphrase = "test-passphrase-that-is-long-enough-000"
}

run "only_the_a2a_path_and_only_the_service_token" {
  command = plan

  assert {
    condition     = cloudflare_zero_trust_access_application.a2a.domain == "team.arcforge.au/a2a/v1"
    error_message = "The app covers the A2A path only, not the whole host."
  }

  assert {
    condition     = cloudflare_zero_trust_access_policy.peer.decision == "non_identity" && length(cloudflare_zero_trust_access_policy.peer.include) == 1
    error_message = "Access lets in only the one peer service token."
  }

  assert {
    condition     = length(cloudflare_zero_trust_access_application.a2a.policies) == 1
    error_message = "No other policy opens the A2A path."
  }
}

run "peer_name_follows_upstream" {
  command = plan

  variables {
    peer = "Claude Threads"
  }

  expect_failures = [var.peer]
}

run "xero_callback_opens_one_exact_path" {
  command = plan

  assert {
    condition     = cloudflare_zero_trust_access_application.xero_callback.domain == "team.arcforge.au/xero/oauth/callback"
    error_message = "The bypass covers the Xero callback path only, not the whole host."
  }

  assert {
    condition     = cloudflare_zero_trust_access_policy.xero_callback.decision == "bypass" && length(cloudflare_zero_trust_access_application.xero_callback.policies) == 1
    error_message = "Only the one bypass policy is on the Xero callback path."
  }
}
