mock_provider "github" {
  mock_data "github_team" {
    defaults = {
      id = "123"
    }
  }
}

variables {
  state_passphrase = "synthetic-test-only-passphrase-not-a-secret"
}

run "off_until_the_step_8_go" {
  command = plan
  plan_options {
    target = [
      github_repository.public,
      github_repository_dependabot_security_updates.public,
      github_repository_vulnerability_alerts.public,
      github_actions_repository_permissions.public,
      github_workflow_repository_permissions.public,
      github_app_installation_repositories.public_app,
      github_team_repository.public_security,
      github_repository_ruleset.public_main,
      github_repository_ruleset.public_tags,
    ]
  }
  assert {
    condition = (
      length(github_repository.public) == 0 &&
      length(github_repository_ruleset.public_main) == 0 &&
      length(github_app_installation_repositories.public_app) == 0
    )
    error_message = "Nothing of the public repo may exist before the step 8 go."
  }
}

run "name_platform_is_refused" {
  command = plan
  plan_options {
    target = [
      github_repository.public,
      github_repository_dependabot_security_updates.public,
      github_repository_vulnerability_alerts.public,
      github_actions_repository_permissions.public,
      github_workflow_repository_permissions.public,
      github_app_installation_repositories.public_app,
      github_team_repository.public_security,
      github_repository_ruleset.public_main,
      github_repository_ruleset.public_tags,
    ]
  }
  variables {
    public_repo_name = "platform"
  }
  expect_failures = [var.public_repo_name]
}

run "public_repo_contract" {
  command = plan
  plan_options {
    target = [
      github_repository.public,
      github_repository_dependabot_security_updates.public,
      github_repository_vulnerability_alerts.public,
      github_actions_repository_permissions.public,
      github_workflow_repository_permissions.public,
      github_app_installation_repositories.public_app,
      github_team_repository.public_security,
      github_repository_ruleset.public_main,
      github_repository_ruleset.public_tags,
    ]
  }
  variables {
    public_repo_enabled        = true
    public_repo_name           = "example-public"
    public_app_installation_id = "999"
  }
  assert {
    condition = (
      github_repository.public[0].visibility == "public" &&
      !github_repository.public[0].has_issues &&
      !github_repository.public[0].has_discussions &&
      !github_repository.public[0].has_wiki &&
      !github_repository.public[0].has_projects &&
      github_repository.public[0].allow_squash_merge &&
      !github_repository.public[0].allow_merge_commit &&
      !github_repository.public[0].allow_rebase_merge &&
      !github_repository.public[0].allow_auto_merge &&
      !github_repository.public[0].auto_init &&
      github_repository.public[0].archive_on_destroy
    )
    error_message = "Outside text off, squash only, no auto-merge, no template commit, never deleted."
  }
  assert {
    condition = (
      github_repository.public[0].security_and_analysis[0].secret_scanning[0].status == "enabled" &&
      github_repository.public[0].security_and_analysis[0].secret_scanning_push_protection[0].status == "enabled"
    )
    error_message = "Secret scanning and push protection must be on."
  }
  assert {
    condition     = github_repository_vulnerability_alerts.public[0].enabled && github_repository_dependabot_security_updates.public[0].enabled
    error_message = "Dependabot alerts and security updates must be on."
  }
  assert {
    condition = (
      github_actions_repository_permissions.public[0].allowed_actions == "selected" &&
      github_actions_repository_permissions.public[0].sha_pinning_required &&
      !github_actions_repository_permissions.public[0].allowed_actions_config[0].verified_allowed &&
      length(github_actions_repository_permissions.public[0].allowed_actions_config[0].patterns_allowed) == 0 &&
      github_workflow_repository_permissions.public[0].default_workflow_permissions == "read" &&
      !github_workflow_repository_permissions.public[0].can_approve_pull_request_reviews
    )
    error_message = "GitHub-owned pinned actions only; a read-only token that never approves."
  }
  assert {
    condition     = github_app_installation_repositories.public_app[0].selected_repositories == toset(["example-public"])
    error_message = "The public App is installed on the public repo and nothing else."
  }
  assert {
    condition = (
      github_repository_ruleset.public_main[0].rules[0].pull_request[0].require_code_owner_review &&
      github_repository_ruleset.public_main[0].rules[0].pull_request[0].require_last_push_approval &&
      github_repository_ruleset.public_main[0].rules[0].pull_request[0].allowed_merge_methods == tolist(["squash"]) &&
      github_repository_ruleset.public_main[0].rules[0].deletion &&
      github_repository_ruleset.public_main[0].rules[0].non_fast_forward &&
      length(github_repository_ruleset.public_main[0].rules[0].required_status_checks[0].required_check) == 1
    )
    error_message = "Public main: code owner review, squash only, no force push, the ci-gate check."
  }
  assert {
    condition = (
      length(github_repository_ruleset.public_main[0].bypass_actors) == 1 &&
      github_repository_ruleset.public_main[0].bypass_actors[0].actor_type == "OrganizationAdmin" &&
      github_repository_ruleset.public_main[0].bypass_actors[0].bypass_mode == "pull_request"
    )
    error_message = "Only the organization owner may bypass, and only by pull request."
  }
  assert {
    condition     = github_team_repository.public_security[0].permission == "push"
    error_message = "The security team needs push access for its review to count."
  }
}

run "needs_name_and_app" {
  command = plan
  plan_options {
    target = [
      github_repository.public,
      github_repository_dependabot_security_updates.public,
      github_repository_vulnerability_alerts.public,
      github_actions_repository_permissions.public,
      github_workflow_repository_permissions.public,
      github_app_installation_repositories.public_app,
      github_team_repository.public_security,
      github_repository_ruleset.public_main,
      github_repository_ruleset.public_tags,
    ]
  }
  variables {
    public_repo_enabled = true
  }
  expect_failures = [github_repository.public]
}
