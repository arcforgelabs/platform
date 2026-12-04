# Source only. Apply through the admitted GitHub stack before any real run.
# No token value passes through OpenTofu state.
resource "github_repository_environment" "clawhub_fergus_release" {
  repository          = "platform"
  environment         = "clawhub-fergus-release"
  can_admins_bypass   = false
  prevent_self_review = false # Samuel can approve a run he dispatched.

  reviewers {
    users = [7961255] # IAMSamuelRodda; verified public GitHub user id
  }

  deployment_branch_policy {
    protected_branches     = false
    custom_branch_policies = true
  }
}

resource "github_repository_environment_deployment_policy" "clawhub_fergus_main" {
  repository     = "platform"
  environment    = github_repository_environment.clawhub_fergus_release.environment
  branch_pattern = "main"
}
