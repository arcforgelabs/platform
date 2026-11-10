# Organization ownership follows openclaw ruleset 15754217, read 7 Nov 2026.
# Current repository-scoped gateway credentials cannot manage this resource.
variable "organization_baseline_enabled" {
  type        = bool
  default     = false
  description = "Enable in reviewed source only after plan support and an approved organization credential route are verified. No permission expansion is implied."
}

variable "platform_required_plan_source_repository_id" {
  type        = number
  default     = null
  description = "Numeric id of the separate private workflow repository. Null keeps the required-plan ruleset at zero instances."

  validation {
    # A null default must not evaluate > or floor. || does not skip that work.
    condition = var.platform_required_plan_source_repository_id == null ? true : (
      var.platform_required_plan_source_repository_id > 0 &&
      var.platform_required_plan_source_repository_id == floor(var.platform_required_plan_source_repository_id)
    )
    error_message = "The source repository id must be a positive integer when set."
  }
}

variable "platform_required_plan_workflow_path" {
  type        = string
  default     = null
  description = "Workflow path inside the separate source repository. Null keeps the required-plan ruleset at zero instances."

  validation {
    condition = (
      var.platform_required_plan_workflow_path == null ? true : can(regex(
        "^\\.github/workflows/[A-Za-z0-9._-]+\\.ya?ml$",
        var.platform_required_plan_workflow_path,
      ))
    )
    error_message = "The workflow path must be one .github/workflows YAML file name."
  }
}

# Pairing cannot live in both variable blocks: each side referencing the other
# is a configuration cycle (OpenTofu 1.13.1). A check block also did not surface
# as an error that expect_failures can see. This built-in resource does.
resource "terraform_data" "platform_required_plan_selectors" {
  lifecycle {
    precondition {
      condition     = (var.platform_required_plan_source_repository_id == null) == (var.platform_required_plan_workflow_path == null)
      error_message = "Set the source repository id and workflow path together, or leave both unset."
    }
  }
}

locals {
  # Writer contracts, not generic exemptions for forks or bots. Direct
  # fast-forward writes in docs, clownfish and releases remain compatible.
  organization_baseline_exclusions = [
    "openclaw",            # .arcforge/sync.sh rebuilds master with force-with-lease
    "openclaw-enterprise", # .arcforge/sync.sh rebuilds master with force-with-lease
    "clawsweeper-state",   # operational state branch; rewrite contract not bounded
    "crabbox",             # mirror-like default branch; sync contract still unproved
  ]
}

resource "github_organization_ruleset" "default_branch" {
  count       = var.organization_baseline_enabled ? 1 : 0
  name        = "protect default branches"
  target      = "branch"
  enforcement = "active"

  conditions {
    repository_name {
      include = ["~ALL"]
      exclude = local.organization_baseline_exclusions
    }
    ref_name {
      include = ["~DEFAULT_BRANCH"]
      exclude = []
    }
  }

  rules {
    deletion         = true
    non_fast_forward = true
  }
  # No bypass actors, PR gate, checks, approvals, signatures or release rules.
  # Product checks remain repository-owned.
}

# Inactive required-plan rule. count stays 0 until both source selectors are
# set in reviewed source. enforcement stays evaluate; active is a later change.
# This does not alter ruleset "main" and adds no bypass actor.
resource "github_organization_ruleset" "platform_required_plan" {
  count       = (var.platform_required_plan_source_repository_id != null && var.platform_required_plan_workflow_path != null) ? 1 : 0
  name        = "platform required plan"
  target      = "branch"
  enforcement = "evaluate"

  conditions {
    repository_name {
      include = ["platform"]
      exclude = []
    }
    ref_name {
      include = ["~DEFAULT_BRANCH"]
      exclude = []
    }
  }

  rules {
    required_workflows {
      do_not_enforce_on_create = false

      required_workflow {
        repository_id = var.platform_required_plan_source_repository_id
        path          = var.platform_required_plan_workflow_path
        # Provider default is "master". The selected route is protected main.
        ref = "refs/heads/main"
      }
    }
  }
}
