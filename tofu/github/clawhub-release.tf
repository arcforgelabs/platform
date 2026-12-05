# Retain the legacy environment and its state address. Do not rename or destroy it.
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

# Samuel created this shared environment through GitHub. Adopt it, never replace it.
import {
  to = github_repository_environment.clawhub_release
  id = "platform:clawhub-release"
}

resource "github_repository_environment" "clawhub_release" {
  repository          = "platform"
  environment         = "clawhub-release"
  can_admins_bypass   = false
  prevent_self_review = false

  reviewers {
    users = [7961255] # IAMSamuelRodda
  }

  deployment_branch_policy {
    protected_branches     = false
    custom_branch_policies = true
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "github_repository_environment_deployment_policy" "clawhub_main" {
  repository     = "platform"
  environment    = github_repository_environment.clawhub_release.environment
  branch_pattern = "main"
}
