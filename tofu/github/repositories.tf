# Existing organisation repositories brought under this stack so
# security_and_analysis can be set in code. Import only; never create.
# Other repo settings stay hand-managed via lifecycle.ignore_changes.

locals {
  # Private repos Samuel approved for secret scanning + push protection.
  # Both are imported; this stack must not create them.
  secret_protection_repos = toset(["platform", "security"])
}

import {
  for_each = local.secret_protection_repos
  to       = github_repository.this[each.key]
  id       = each.key
}

resource "github_repository" "this" {
  for_each = local.secret_protection_repos

  name       = each.key
  visibility = "private"

  # Private repos need GitHub Secret Protection (Team/Enterprise). With split
  # Secret Protection licensing, omit advanced_security (provider errors if
  # that block is set). See README "Licensing".
  security_and_analysis {
    secret_scanning {
      status = "enabled"
    }
    secret_scanning_push_protection {
      status = "enabled"
    }
  }

  lifecycle {
    # Dropping a name from secret_protection_repos (or renaming a key) must
    # not delete the real GitHub repository. Remove from state instead; see
    # README.
    prevent_destroy = true

    ignore_changes = [
      description,
      homepage_url,
      has_issues,
      has_projects,
      has_wiki,
      has_downloads,
      has_discussions,
      allow_merge_commit,
      allow_squash_merge,
      allow_rebase_merge,
      allow_auto_merge,
      allow_update_branch,
      allow_forking,
      delete_branch_on_merge,
      squash_merge_commit_title,
      squash_merge_commit_message,
      merge_commit_title,
      merge_commit_message,
      archived,
      archive_on_destroy,
      topics,
      is_template,
      web_commit_signoff_required,
      vulnerability_alerts,
      pages,
      template,
      default_branch,
      gitignore_template,
      license_template,
      auto_init,
      private,
    ]
  }
}
