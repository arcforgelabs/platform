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

run "console_copies_are_deleted_only_after_their_lock" {
  command = plan
  assert {
    condition     = cloudflare_r2_bucket_lifecycle.console_pg_backups.rules[0].delete_objects_transition.condition.max_age > cloudflare_r2_bucket_lock.console_pg_backups.rules[0].condition.max_age_seconds
    error_message = "The console copies' delete rule must come after their lock ends."
  }
}

run "runner_canary_state_is_separate" {
  command = plan

  assert {
    condition     = cloudflare_r2_bucket.state["runner-canary"].name == "arcforge-platform-tfstate-runner-canary"
    error_message = "The canary needs its own state bucket for a bucket-scoped credential."
  }

  assert {
    condition     = cloudflare_r2_bucket.state["customers"].name == "arcforge-platform-tfstate-customers"
    error_message = "The existing customer state bucket must keep its address and name."
  }
}
