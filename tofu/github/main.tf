variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/github.sops.yaml. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

locals {
  # Checks that must pass before a merge. Each name is a job in
  # .github/workflows/. 15368 is the GitHub Actions app, so no other app or
  # token can post a status with the same name.
  github_actions_app_id = 15368
  # One required check, as upstream openclaw/openclaw requires openclaw/ci-gate,
  # in the CI-only ruleset "ci-gate" below.
  # platform/ci-gate (.github/workflows/ci.yml) passes when every lane that the
  # preflight job selected passed. A new lane needs no ruleset change.
  required_checks = [
    "platform/ci-gate",
  ]
}

# Ruleset "main" was made by hand on 8 October 2026. This import brings it
# under this stack; the first apply then changes it to the rules below.
import {
  to = github_repository_ruleset.main
  id = "platform:24701994"
}

resource "github_repository_ruleset" "main" {
  name        = "main"
  repository  = "platform"
  target      = "branch"
  enforcement = "active"

  conditions {
    ref_name {
      include = ["~DEFAULT_BRANCH"]
      exclude = []
    }
  }

  rules {
    deletion                = true
    non_fast_forward        = true
    required_linear_history = true
    # Samuel adopted the assessed target on 7 November 2026 (platform#97).
    # Normal GitHub squash merges sign the integration, not every PR commit.
    required_signatures = false

    pull_request {
      # Samuel removed mandatory GitHub approvals on 7 November 2026.
      # CODEOWNERS remains review routing, not an approval gate.
      required_approving_review_count   = 0
      require_code_owner_review         = false
      dismiss_stale_reviews_on_push     = true
      require_last_push_approval        = false
      required_review_thread_resolution = false
      allowed_merge_methods             = ["squash"]
    }
  }

  # The required check lives in its own CI-only ruleset below, as upstream
  # requires for its inherited-CI route: a CI-only bypass grant then never
  # covers these rules. Create it first, so the check is never missing.
  depends_on = [github_repository_ruleset.ci_gate]

  # Keep the existing admin bypass limited to pull requests and audited.
  bypass_actors {
    actor_type  = "OrganizationAdmin"
    bypass_mode = "pull_request"
  }

  bypass_actors {
    actor_id    = 5 # the repository admin role
    actor_type  = "RepositoryRole"
    bypass_mode = "pull_request"
  }
}

# CI-only ruleset, as upstream openclaw/openclaw keeps openclaw/ci-gate: one
# rule, the platform/ci-gate check from GitHub Actions (app 15368), and nothing
# else. A maintainer with pull-request bypass on this ruleset can land a PR whose
# only red is an attributed pre-existing failure, while ruleset "main" still
# applies (docs/github-alignment/platform-landing.md, inherited CI). A failed or
# missing check stays a block for everyone else.
# Ruleset "ci-gate" was made in the GitHub UI on 11 November 2026 (Deploy
# #990), with the same settings as below. This import brings it under this stack.
import {
  to = github_repository_ruleset.ci_gate
  id = "platform:27005264"
}

resource "github_repository_ruleset" "ci_gate" {
  name        = "ci-gate"
  repository  = "platform"
  target      = "branch"
  enforcement = "active"

  conditions {
    ref_name {
      include = ["~DEFAULT_BRANCH"]
      exclude = []
    }
  }

  rules {
    required_status_checks {
      strict_required_status_checks_policy = false
      do_not_enforce_on_create             = false

      dynamic "required_check" {
        for_each = local.required_checks
        content {
          context        = required_check.value
          integration_id = local.github_actions_app_id
        }
      }
    }
  }

  # The same administrators as ruleset "main", pull requests only. No new
  # grant: add a dedicated CI-bypass team here only with Samuel's approval.
  bypass_actors {
    actor_type  = "OrganizationAdmin"
    bypass_mode = "pull_request"
  }

  bypass_actors {
    actor_id    = 5 # the repository admin role
    actor_type  = "RepositoryRole"
    bypass_mode = "pull_request"
  }
}

# Release channels (docs/releasing.md), as upstream openclaw/openclaw: main is
# dev; release/YYYY.M.N carries one train's beta and stable tags for outside
# users. A release branch takes fixes only, as cherry-pick pull requests with
# the same check as main.
resource "github_repository_ruleset" "release_branches" {
  name        = "release branches"
  repository  = "platform"
  target      = "branch"
  enforcement = "active"

  conditions {
    ref_name {
      include = ["refs/heads/release/*"]
      exclude = []
    }
  }

  rules {
    deletion                = true
    non_fast_forward        = true
    required_linear_history = true
    required_signatures     = false

    pull_request {
      required_approving_review_count   = 0
      require_code_owner_review         = false
      dismiss_stale_reviews_on_push     = true
      require_last_push_approval        = false
      required_review_thread_resolution = false
      allowed_merge_methods             = ["squash"]
    }

    required_status_checks {
      strict_required_status_checks_policy = false
      do_not_enforce_on_create             = true

      dynamic "required_check" {
        for_each = local.required_checks
        content {
          context        = required_check.value
          integration_id = local.github_actions_app_id
        }
      }
    }
  }

  bypass_actors {
    actor_type  = "OrganizationAdmin"
    bypass_mode = "pull_request"
  }

  bypass_actors {
    actor_id    = 5 # the repository admin role
    actor_type  = "RepositoryRole"
    bypass_mode = "pull_request"
  }
}

# Release tags never move and are never deleted (upstream: "Keep tags
# immutable: never move or reuse a tag"). A fix gets a new version. No bypass.
resource "github_repository_ruleset" "release_tags" {
  name        = "release tags"
  repository  = "platform"
  target      = "tag"
  enforcement = "active"

  conditions {
    ref_name {
      include = ["refs/tags/v*"]
      exclude = []
    }
  }

  rules {
    deletion         = true
    update           = true
    non_fast_forward = true
  }
}

# Labels on this repo, from .github/labels.json (platform#250, phase 1). The
# path rules in .github/labeler.yml use them. A label made by hand and not in
# the file is left alone; add it to the file to manage it. Removing a label
# from the file deletes it from GitHub on the next apply.
locals {
  labels = { for l in jsondecode(file("${path.module}/../../.github/labels.json")).labels : l.name => l }

  # Labels made by hand before this stack managed them, brought in by the
  # import below. The provider cannot create a label that already exists.
  labels_made_by_hand = [
    "blocked", "break-glass", "bug", "deploy", "documentation", "drift",
    "duplicate", "enhancement", "good first issue", "help wanted",
    "in-progress", "invalid", "needs-samuel", "question", "step",
    "supplier-gate", "wontfix",
    # Made by Dependabot (.github/dependabot.yml) before this list held them.
    "dependencies", "github_actions", "terraform",
    # Made live before the Deploy #990 apply (platform#990); that apply's
    # creates failed with "already exists".
    "stack: arc-a2a", "stack: console", "stack: crabbox-coordinator",
    "stack: keycloak", "stack: keycloak-host", "stack: maintenance-gateway",
    "stack: octopool", "stack: work-gateway",
  ]
}

import {
  for_each = toset(local.labels_made_by_hand)
  to       = github_issue_label.platform[each.key]
  id       = "platform:${each.key}"
}

resource "github_issue_label" "platform" {
  for_each    = local.labels
  repository  = "platform"
  name        = each.key
  color       = each.value.color
  description = each.value.description
}
