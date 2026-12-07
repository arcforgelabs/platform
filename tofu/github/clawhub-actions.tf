# Adopt the private repository policy, not the organization policy.
# Repository review selects an immutable workflow commit and matching CLI source.
import {
  to = github_actions_repository_permissions.platform
  id = "platform"
}

resource "github_actions_repository_permissions" "platform" {
  repository           = "platform"
  enabled              = true
  allowed_actions      = "selected"
  sha_pinning_required = false

  allowed_actions_config {
    github_owned_allowed = true
    verified_allowed     = true
    patterns_allowed = [
      "actions/*",
      "pnpm/action-setup",
      "openclaw/clawhub/.github/workflows/package-publish.yml@*",
    ]
  }

  lifecycle {
    prevent_destroy = true
  }
}
