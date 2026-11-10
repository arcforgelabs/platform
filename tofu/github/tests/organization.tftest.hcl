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

run "required_plan_absent_by_default" {
  command = plan
  plan_options {
    target = [github_organization_ruleset.platform_required_plan]
  }
  assert {
    condition     = length(github_organization_ruleset.platform_required_plan) == 0
    error_message = "The required-plan ruleset must stay at zero instances until both selectors are set."
  }
}

run "required_plan_evaluate_contract" {
  command = plan
  variables {
    platform_required_plan_source_repository_id = 424242
    platform_required_plan_workflow_path        = ".github/workflows/required-plan.yml"
  }
  plan_options {
    target = [github_organization_ruleset.platform_required_plan]
  }
  assert {
    condition = (
      length(github_organization_ruleset.platform_required_plan) == 1 &&
      github_organization_ruleset.platform_required_plan[0].enforcement == "evaluate" &&
      length(github_organization_ruleset.platform_required_plan[0].rules[0].required_workflows) == 1 &&
      length(github_organization_ruleset.platform_required_plan[0].rules[0].required_workflows[0].required_workflow) == 1 &&
      github_organization_ruleset.platform_required_plan[0].rules[0].required_workflows[0].do_not_enforce_on_create == false &&
      one(github_organization_ruleset.platform_required_plan[0].rules[0].required_workflows[0].required_workflow).repository_id == 424242 &&
      one(github_organization_ruleset.platform_required_plan[0].rules[0].required_workflows[0].required_workflow).path == ".github/workflows/required-plan.yml" &&
      one(github_organization_ruleset.platform_required_plan[0].rules[0].required_workflows[0].required_workflow).ref == "refs/heads/main" &&
      toset(github_organization_ruleset.platform_required_plan[0].conditions[0].repository_name[0].include) == toset(["platform"]) &&
      toset(github_organization_ruleset.platform_required_plan[0].conditions[0].ref_name[0].include) == toset(["~DEFAULT_BRANCH"]) &&
      length(github_organization_ruleset.platform_required_plan[0].bypass_actors) == 0 &&
      length(github_organization_ruleset.platform_required_plan[0].rules[0].pull_request) == 0 &&
      length(github_organization_ruleset.platform_required_plan[0].rules[0].required_status_checks) == 0
    )
    error_message = "The inactive required-plan rule must be evaluate-only, main-ref, platform-only, and without bypass, pull-request, or status-check rules."
  }
}

run "required_plan_rejects_path_outside_workflows" {
  command = plan
  variables {
    platform_required_plan_source_repository_id = 424242
    platform_required_plan_workflow_path        = "workflows/required-plan.yml"
  }
  plan_options {
    target = [github_organization_ruleset.platform_required_plan]
  }
  expect_failures = [
    var.platform_required_plan_workflow_path,
  ]
}

run "required_plan_rejects_repository_id_without_path" {
  command = plan
  variables {
    platform_required_plan_source_repository_id = 424242
  }
  plan_options {
    target = [github_organization_ruleset.platform_required_plan]
  }
  expect_failures = [
    var.platform_required_plan_workflow_path,
  ]
}

run "required_plan_rejects_path_without_repository_id" {
  command = plan
  variables {
    platform_required_plan_workflow_path = ".github/workflows/required-plan.yml"
  }
  plan_options {
    target = [github_organization_ruleset.platform_required_plan]
  }
  expect_failures = [
    var.platform_required_plan_workflow_path,
  ]
}

run "required_plan_rejects_non_positive_repository_id" {
  command = plan
  variables {
    platform_required_plan_source_repository_id = 0
    platform_required_plan_workflow_path        = ".github/workflows/required-plan.yml"
  }
  plan_options {
    target = [github_organization_ruleset.platform_required_plan]
  }
  expect_failures = [
    var.platform_required_plan_source_repository_id,
  ]
}

run "required_plan_rejects_fractional_repository_id" {
  command = plan
  variables {
    platform_required_plan_source_repository_id = 1.5
    platform_required_plan_workflow_path        = ".github/workflows/required-plan.yml"
  }
  plan_options {
    target = [github_organization_ruleset.platform_required_plan]
  }
  expect_failures = [
    var.platform_required_plan_source_repository_id,
  ]
}

run "required_plan_rejects_negative_repository_id" {
  command = plan
  variables {
    platform_required_plan_source_repository_id = -3
    platform_required_plan_workflow_path        = ".github/workflows/required-plan.yml"
  }
  plan_options {
    target = [github_organization_ruleset.platform_required_plan]
  }
  expect_failures = [
    var.platform_required_plan_source_repository_id,
  ]
}
