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
  required_checks = [
    "context",     # pr-context.yml: the four pull request sections
    "static",      # plan.yml: format and validate
    "plan",        # plan.yml: tofu plan on the gateway runner
    "role-test",   # role-tests.yml: attack tests on the gateway runner's root scripts
    "box-policy",  # box-gates.yml: every server has a closed firewall, Ubuntu 26.04, no SSH passwords (platform#254)
    "secret-scan", # box-gates.yml: no secret in plain text (platform#254)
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
    # A squash merge made on github.com is signed by GitHub, so this holds
    # for every merge through a pull request.
    required_signatures = true

    pull_request {
      required_approving_review_count = 1
      # Every path has a code owner (.github/CODEOWNERS), so every pull
      # request needs Samuel's review or his bypass. That includes
      # .github/workflows/, where a pull request could otherwise weaken its
      # own required checks, and tofu/github/, where it could weaken these
      # rules.
      require_code_owner_review         = true
      dismiss_stale_reviews_on_push     = true
      require_last_push_approval        = false
      required_review_thread_resolution = false
      allowed_merge_methods             = ["squash"]
    }

    required_status_checks {
      strict_required_status_checks_policy = true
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

  # Admins may bypass only inside a pull request: GitHub does not let Samuel
  # approve his own pull request, so he merges his own with the bypass. Nobody
  # can push to main directly or force-push, and the bypass is in the audit
  # log.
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
