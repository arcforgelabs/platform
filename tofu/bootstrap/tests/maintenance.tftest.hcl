mock_provider "cloudflare" {}

variables {
  state_passphrase = "synthetic-offline-passphrase-at-least-32-characters"
}

run "maintenance_state_is_separate" {
  command = plan
  assert {
    condition     = cloudflare_r2_bucket.state["maintenance-gateway"].name == "arcforge-platform-tfstate-maintenance-gateway"
    error_message = "The maintenance host needs its own state bucket."
  }
  assert {
    condition     = cloudflare_r2_bucket.state["customers"].name == "arcforge-platform-tfstate-customers"
    error_message = "Do not reuse or rename the customer state bucket."
  }
}
