# Contract: least-privilege first consumer, append-only credential generations,
# exact supported-issuer candidate claims. Mocks do not prove API acceptance.
mock_provider "tailscale" {}

variables {
  state_passphrase = "synthetic-passphrase-not-a-real-key-0000000"
}

run "logging_first_exact_scopes_and_no_box_activation" {
  command = plan

  assert {
    condition = (
      length(tailscale_oauth_client.stack) == 3 &&
      tailscale_oauth_client.stack["tailscale-logs/plan/initial"].scopes == toset(["log_streaming:read"]) &&
      tailscale_oauth_client.stack["tailscale-logs/apply/initial"].scopes == toset(["log_streaming"]) &&
      length(tailscale_oauth_client.stack["tailscale-logs/apply/initial"].tags) == 0 &&
      length(tailscale_federated_identity.logs_plan) == 0
    )
    error_message = "Prove logging first: distinct exact scopes, no box clients or unproved federation enabled."
  }
}

run "retained_rotation_and_box_tag_boundaries" {
  command = plan

  variables {
    enable_box_clients = true
    generations        = ["initial", "next"]
    active_generation  = "next"
  }

  assert {
    condition = (
      contains(keys(tailscale_oauth_client.stack), "customers/apply/initial") &&
      tailscale_oauth_client.stack["customers/apply/next"].scopes == toset(["auth_keys"]) &&
      tailscale_oauth_client.stack["customers/apply/next"].tags == toset(["tag:customer"]) &&
      tailscale_oauth_client.stack["customers/plan/next"].scopes == toset(["auth_keys:read"]) &&
      length(tailscale_oauth_client.stack["customers/plan/next"].tags) == 0 &&
      output.publication["customers/apply"].generation == "next" &&
      output.publication["customers/apply"].secret_env == "TF_VAR_tailscale_oauth_client"
    )
    error_message = "Rotation must retain old clients and publish only the new generation with exact box tags/scopes."
  }
}

run "refuse_unretained_generation" {
  command = plan

  variables {
    active_generation = "not-retained"
  }

  expect_failures = [var.active_generation]
}

run "federation_candidate_is_bound_not_acceptance" {
  command = plan

  variables {
    enable_github_plan_federation = true
  }

  assert {
    condition = (
      tailscale_federated_identity.logs_plan[0].issuer == "https://token.actions.githubusercontent.com" &&
      tailscale_federated_identity.logs_plan[0].subject == "repo:arcforgelabs/platform:ref:refs/heads/main" &&
      tailscale_federated_identity.logs_plan[0].custom_claim_rules["workflow_ref"] == "arcforgelabs/platform/.github/workflows/plan.yml@refs/heads/main" &&
      tailscale_federated_identity.logs_plan[0].scopes == toset(["log_streaming:read"]) &&
      tailscale_federated_identity.logs_plan[0].custom_claim_rules["event_name"] == "push" &&
      length(tailscale_oauth_client.stack) == 3
    )
    error_message = "Candidate must be GitHub main/workflow bound, read-only, and retain OAuth until real exchange proof."
  }
}
