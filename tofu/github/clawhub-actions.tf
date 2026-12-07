# Adopt the private Platform repository's existing Actions policy.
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
      "openclaw/clawhub/.github/workflows/package-publish.yml@9eff61d0da2252e143016651fe5846134e4e6149",
    ]
  }

  lifecycle {
    prevent_destroy = true
  }
}
