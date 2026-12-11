# The GitHub approval authorizes the exact release cut. The environment has no provider credentials.
resource "github_repository_environment" "production_release" {
  repository        = "platform"
  environment       = "production-release"
  can_admins_bypass = false

  reviewers {
    teams = [17535378] # arcforgelabs/production-deployers
  }

  deployment_branch_policy {
    protected_branches     = false
    custom_branch_policies = true
  }
}

resource "github_repository_environment_deployment_policy" "production_release_main" {
  repository     = "platform"
  environment    = github_repository_environment.production_release.environment
  branch_pattern = "main"
}
