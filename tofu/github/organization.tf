# Organization ownership follows openclaw ruleset 15754217, read 7 Nov 2026.
# Current repository-scoped gateway credentials cannot manage this resource.
variable "organization_baseline_enabled" {
  type        = bool
  default     = false
  description = "Enable in reviewed source only after plan support and an approved organization credential route are verified. No permission expansion is implied."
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
