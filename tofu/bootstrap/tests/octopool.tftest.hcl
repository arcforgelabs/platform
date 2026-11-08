mock_provider "cloudflare" {}
variables {
  state_passphrase = "synthetic-state-key-at-least-32-characters"
}
run "separate_state_and_logs" {
  command = plan
  assert {
    condition     = cloudflare_r2_bucket.state["octopool"].name == "arcforge-platform-tfstate-octopool" && cloudflare_r2_bucket.octopool_actions_logs.name == "arcforge-octopool-actions-logs" && cloudflare_r2_bucket.octopool_actions_logs.location == "wnam"
    error_message = "Octopool must not share another stack's state or log bucket."
  }
}
