mock_provider "github" {}

variables {
  state_passphrase = "synthetic-test-only-passphrase-not-a-secret"
}

run "disabled_without_organization_credentials" {
  command = plan
  plan_options {
    target = [github_organization_ruleset.default_branch]
  }
  assert {
    condition     = length(github_organization_ruleset.default_branch) == 0
    error_message = "Unverified organization credentials must not activate the baseline."
  }
}

run "minimal_organization_contract" {
  command = plan
  variables {
    organization_baseline_enabled = true
  }
  plan_options {
    target = [github_organization_ruleset.default_branch]
  }
  assert {
    condition = (
      github_organization_ruleset.default_branch[0].target == "branch" &&
      github_organization_ruleset.default_branch[0].enforcement == "active" &&
      toset(github_organization_ruleset.default_branch[0].conditions[0].ref_name[0].include) == toset(["~DEFAULT_BRANCH"]) &&
      toset(github_organization_ruleset.default_branch[0].conditions[0].repository_name[0].include) == toset(["~ALL"]) &&
      toset(github_organization_ruleset.default_branch[0].conditions[0].repository_name[0].exclude) == toset(["openclaw", "openclaw-enterprise", "clawsweeper-state", "crabbox"])
    )
    error_message = "Protect all default branches except the four bounded writer contracts."
  }
  assert {
    condition = (
      github_organization_ruleset.default_branch[0].rules[0].deletion &&
      github_organization_ruleset.default_branch[0].rules[0].non_fast_forward &&
      length(github_organization_ruleset.default_branch[0].bypass_actors) == 0 &&
      length(github_organization_ruleset.default_branch[0].rules[0].pull_request) == 0 &&
      length(github_organization_ruleset.default_branch[0].rules[0].required_status_checks) == 0 &&
      alltrue([for name, value in github_organization_ruleset.default_branch[0].rules[0] :
        contains(["deletion", "non_fast_forward"], name) ||
        value == null || value == false || try(length(value) == 0, false)
      ])
    )
    error_message = "The organization must not acquire a blanket PR/check/signature policy or bypass."
  }
}

