mock_provider "github" {}

variables {
  state_passphrase = "synthetic-test-only-passphrase-not-a-secret"
}

run "fergus_release_requires_samuel_on_main" {
  command = plan
  plan_options {
    target = [
      github_repository_environment.clawhub_fergus_release,
      github_repository_environment_deployment_policy.clawhub_fergus_main,
    ]
  }
  assert {
    condition = (
      github_repository_environment.clawhub_fergus_release.environment == "clawhub-fergus-release" &&
      github_repository_environment.clawhub_fergus_release.can_admins_bypass == false &&
      github_repository_environment.clawhub_fergus_release.prevent_self_review == false &&
      github_repository_environment.clawhub_fergus_release.reviewers[0].users == toset([7961255]) &&
      github_repository_environment.clawhub_fergus_release.deployment_branch_policy[0].custom_branch_policies == true &&
      github_repository_environment.clawhub_fergus_release.deployment_branch_policy[0].protected_branches == false
    )
    error_message = "Fergus publication needs Samuel's review in its own main-only environment, without admin bypass."
  }
  assert {
    condition     = github_repository_environment_deployment_policy.clawhub_fergus_main.branch_pattern == "main"
    error_message = "Only main may publish Fergus; tags and other branches must be refused."
  }
}

run "shared_release_requires_samuel_on_main" {
  command = plan
  variables {
    clawhub_release_adopt = false # OpenTofu mock providers cannot import.
  }
  plan_options {
    target = [
      github_repository_environment.clawhub_release,
      github_repository_environment_deployment_policy.clawhub_main,
    ]
  }
  assert {
    condition = (
      github_repository_environment.clawhub_release.environment == "clawhub-release" &&
      github_repository_environment.clawhub_release.can_admins_bypass == false &&
      github_repository_environment.clawhub_release.prevent_self_review == false &&
      github_repository_environment.clawhub_release.reviewers[0].users == toset([7961255]) &&
      github_repository_environment.clawhub_release.deployment_branch_policy[0].custom_branch_policies == true &&
      github_repository_environment.clawhub_release.deployment_branch_policy[0].protected_branches == false
    )
    error_message = "Shared publication needs Samuel's review in its own main-only environment, without admin bypass."
  }
  assert {
    condition     = github_repository_environment_deployment_policy.clawhub_main.branch_pattern == "main"
    error_message = "Only main may publish packages; tags and other branches must be refused."
  }
}
