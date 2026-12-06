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

# Same test-only adoption switch as security-team.tf. Real plans retain import.
variable "clawhub_release_adopt" {
  type        = bool
  default     = true
  description = "Adopt the existing shared environment. Set false only in tofu test."
}

# Samuel created this shared environment through GitHub. Adopt it, never replace it.
import {
  for_each = var.clawhub_release_adopt ? toset(["platform:clawhub-release"]) : toset([])
  to       = github_repository_environment.clawhub_release
  id       = each.key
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
    # GitHub settings own reviewer selection and self-review policy.
    # Never restore the creation seed above over operator choices.
    ignore_changes = [reviewers, prevent_self_review]
  }
}

resource "github_repository_environment_deployment_policy" "clawhub_main" {
  repository     = "platform"
  environment    = github_repository_environment.clawhub_release.environment
  branch_pattern = "main"
}
