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
      "openclaw/clawhub/.github/workflows/package-publish.yml@9df44b87850c142bee56db44d86417be0c0f0efd",
    ]
  }

  lifecycle {
    prevent_destroy = true
  }
}
