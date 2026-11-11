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

run "platform_ci_gate_is_its_own_ruleset" {
  command = plan
  plan_options {
    # Ruleset main is imported, and a test cannot plan an import.
    target = [github_repository_ruleset.ci_gate]
  }
  assert {
    condition = (
      length(github_repository_ruleset.ci_gate.rules[0].required_status_checks) == 1 &&
      github_repository_ruleset.ci_gate.rules[0].required_status_checks[0].strict_required_status_checks_policy == false &&
      [for c in github_repository_ruleset.ci_gate.rules[0].required_status_checks[0].required_check : [c.context, c.integration_id]] == [["platform/ci-gate", 15368]] &&
      alltrue([for name, value in github_repository_ruleset.ci_gate.rules[0] :
        name == "required_status_checks" ||
        value == null || value == false || try(length(value) == 0, false)
      ])
    )
    error_message = "Ruleset ci-gate must hold only the platform/ci-gate check from GitHub Actions, as upstream's CI-only rule."
  }
  assert {
    condition     = alltrue([for b in github_repository_ruleset.ci_gate.bypass_actors : b.bypass_mode == "pull_request"]) && length(github_repository_ruleset.ci_gate.bypass_actors) == 2
    error_message = "Only the existing administrators may bypass the CI gate, and only on a pull request."
  }
}
