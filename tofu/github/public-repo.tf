# The new public repository of the go-public route (platform#1306, step 8).
#
# Settings first, code after: this file holds every setting of the new repo
# that the provider can hold. The two settings it cannot hold (outside
# contributor approval and private vulnerability reporting) and the proofs
# that no public job can reach our own CI box are in
# scripts/public-repo/settings-check, which reads them back and sets only
# those two.
#
# OFF by default. public_repo_enabled = true is a reviewed source change, made
# only in the step 8 pull request, after Samuel's go for step 8 (it cannot be
# undone: a public repo can be read and cloned at once). It also needs a
# credential that can make a repo in the organization: today's gateway token
# is for one repo only (README, "Credentials and state"). Same admission rule
# as organization.tf: no personal token, no settings UI write.

variable "public_repo_enabled" {
  type        = bool
  default     = false
  description = "Make the new public repo. Set true only in the step 8 pull request, after Samuel's go (platform#1306)."
}

variable "public_repo_name" {
  type        = string
  default     = ""
  description = "Name of the new public repo. It must not be \"platform\": this private repo keeps its name, so old platform#N links still point here."

  validation {
    condition     = var.public_repo_name == "" || (var.public_repo_name != "platform" && can(regex("^[a-z0-9][a-z0-9-]{1,38}$", var.public_repo_name)))
    error_message = "Use a new lowercase name, not \"platform\"."
  }
}

variable "public_app_installation_id" {
  type        = string
  default     = ""
  description = "Installation id of the public-only GitHub App (scripts/public-repo/public-app-manifest.json). This stack holds its repository list to the public repo and nothing else."
}

variable "security_team_slug" {
  type        = string
  default     = "arcforgelabs-secops"
  description = "The arcforgelabs security team of step 1h (arcforgelabs-secops, as upstream @openclaw/openclaw-secops; made by Samuel, brought under code in #1421). It is the only code owner of the gate files in the public repo."
}

locals {
  public_repo = var.public_repo_enabled ? 1 : 0

  # Actions the public repo may run. All are GitHub's own; every use is
  # pinned to a full commit (sha_pinning_required). A new owner is a reviewed
  # change here, not an org-wide grant. The ClawHub reusable workflow is not
  # on this list: a publish from the public repo is a release decision for
  # later (docs/releasing.md).
  public_actions_patterns = []
}

resource "github_repository" "public" {
  count       = local.public_repo
  name        = var.public_repo_name
  description = "Arc Forge Platform: the design and code of the platform. Live state stays private."
  visibility  = "public"

  # Outside text: issues, discussions, wiki and projects are off (step 8).
  # Pull request comments stay; one agent with no production route reads them.
  has_issues      = false
  has_discussions = false
  has_wiki        = false
  has_projects    = false

  # Squash only, as the private repo. No auto-merge: a merge is a person's act.
  allow_merge_commit     = false
  allow_rebase_merge     = false
  allow_squash_merge     = true
  allow_auto_merge       = false
  allow_update_branch    = true
  delete_branch_on_merge = true
  allow_forking          = true # outside contributors send fork pull requests

  # One clean commit comes from the import manifest, never from a template.
  auto_init          = false
  archive_on_destroy = true # a destroy never deletes public history

  security_and_analysis {
    secret_scanning {
      status = "enabled"
    }
    secret_scanning_push_protection {
      status = "enabled"
    }
  }

  lifecycle {
    prevent_destroy = true

    precondition {
      condition     = var.public_repo_name != "" && var.public_app_installation_id != ""
      error_message = "The public repo needs its name and the installation id of its own App before it is made."
    }
  }
}

resource "github_repository_vulnerability_alerts" "public" {
  count      = local.public_repo
  repository = github_repository.public[0].name
  enabled    = true
}

resource "github_repository_dependabot_security_updates" "public" {
  count      = local.public_repo
  repository = github_repository.public[0].name
  enabled    = true
}

# Actions on: GitHub's own actions only, each pinned to a commit.
resource "github_actions_repository_permissions" "public" {
  count                = local.public_repo
  repository           = github_repository.public[0].name
  enabled              = true
  allowed_actions      = "selected"
  sha_pinning_required = true

  allowed_actions_config {
    github_owned_allowed = true
    verified_allowed     = false
    patterns_allowed     = local.public_actions_patterns
  }
}

# The workflow token reads only, and it never approves a pull request.
resource "github_workflow_repository_permissions" "public" {
  count                            = local.public_repo
  repository                       = github_repository.public[0].name
  default_workflow_permissions     = "read"
  can_approve_pull_request_reviews = false
}

# The public-only App is installed on this repo and on no other repo. An
# apply puts the list back if someone adds a repo by hand.
resource "github_app_installation_repositories" "public_app" {
  count                 = local.public_repo
  installation_id       = var.public_app_installation_id
  selected_repositories = [github_repository.public[0].name]
}

# The security team reads the repo with push access, so its review counts as
# a code owner review. CODEOWNERS in the imported tree names it on the gate
# files only (scripts/public-repo/import-manifest checks this).
data "github_team" "security" {
  count = local.public_repo
  slug  = var.security_team_slug
}

resource "github_team_repository" "public_security" {
  count      = local.public_repo
  team_id    = data.github_team.security[0].id
  repository = github_repository.public[0].name
  permission = "push"
}

resource "github_repository_ruleset" "public_main" {
  count       = local.public_repo
  name        = "main"
  repository  = github_repository.public[0].name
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
    required_signatures     = false

    pull_request {
      # Step 1h: a code owner review is required, and CODEOWNERS names the
      # security team on the gate files only. The rest of the repo keeps the
      # 7 Nov 2026 rule of no required approvals.
      required_approving_review_count   = 0
      require_code_owner_review         = true
      dismiss_stale_reviews_on_push     = true
      require_last_push_approval        = true
      required_review_thread_resolution = false
      allowed_merge_methods             = ["squash"]
    }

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

  # Break-glass only, pull requests only: the organization owner. After step
  # 8z that is the hardware-key-only identity account. No repository-role,
  # team or App bypass, so no agent token can skip the rules.
  bypass_actors {
    actor_type  = "OrganizationAdmin"
    bypass_mode = "pull_request"
  }
}

resource "github_repository_ruleset" "public_tags" {
  count       = local.public_repo
  name        = "release tags"
  repository  = github_repository.public[0].name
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
