mock_provider "github" {}

variables {
  state_passphrase = "synthetic-test-only-passphrase-not-a-secret"
}

# platform#1306 step 6: pull request code never gets the leak guard key.
run "leak_guard_environment_admits_main_only" {
  command = plan
  plan_options {
    target = [
      github_repository_environment.leak_guard,
      github_repository_environment_deployment_policy.leak_guard_main,
    ]
  }
  assert {
    condition = (
      github_repository_environment.leak_guard.environment == "leak-guard" &&
      github_repository_environment.leak_guard.can_admins_bypass == false &&
      github_repository_environment.leak_guard.deployment_branch_policy[0].custom_branch_policies == true &&
      github_repository_environment.leak_guard.deployment_branch_policy[0].protected_branches == false
    )
    error_message = "The leak-guard environment must admit named branches only, with no admin bypass."
  }
  assert {
    condition     = github_repository_environment_deployment_policy.leak_guard_main.branch_pattern == "main"
    error_message = "Only main may enter the leak-guard environment."
  }
}
