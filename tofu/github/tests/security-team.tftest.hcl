mock_provider "github" {}

variables {
  state_passphrase = "synthetic-test-only-passphrase-not-a-secret"
}

run "off_without_organization_credentials" {
  command = plan
  plan_options {
    target = [github_team.security, github_team_membership.security_owner, github_team_repository.security_platform]
  }
  assert {
    condition     = length(github_team.security) == 0 && length(github_team_membership.security_owner) == 0 && length(github_team_repository.security_platform) == 0
    error_message = "The security team needs an approved organization credential route first."
  }
}

run "one_member_write_access_only" {
  command = plan
  variables {
    security_team_enabled = true
    security_team_adopt   = false
  }
  plan_options {
    target = [github_team.security, github_team_membership.security_owner, github_team_repository.security_platform]
  }
  assert {
    condition = (
      github_team.security[0].name == "arcforgelabs-secops" &&
      github_team.security[0].privacy == "closed" &&
      github_team_membership.security_owner[0].username == "IAMSamuelRodda" &&
      github_team_membership.security_owner[0].role == "maintainer" &&
      github_team_repository.security_platform[0].repository == "platform" &&
      github_team_repository.security_platform[0].permission == "push"
    )
    error_message = "Samuel's account is the only member, and the team gets write access to platform only, not admin."
  }
}
