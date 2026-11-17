# #1306 step 1h: a security team is the only code owner of the gate files
# (upstream pattern: @openclaw/openclaw-secops). Samuel, 16 Nov 2026: his own
# account is the only member for now; restricted accounts and other people
# join later, after the infrastructure is in place. Only Samuel sends an
# invite; an agent never adds a member. The name follows upstream
# (@openclaw/openclaw-secops: organisation name plus "-secops").
#
# Samuel made the team by hand on 16 Nov 2026 (Visible, no parent, Write on
# platform), because no organisation credential route exists yet. The import
# blocks below adopt it when the stack is turned on; nothing is made twice.
#
# A team is an organization resource, and the repository-scoped gateway
# credentials cannot manage it (organization.tf). So it stays off until an
# approved organization credential route exists.
#
# Required review stays off on purpose (7 Nov 2026 rule). While the only member
# is also the author of most pull requests, a required team review cannot be
# given (GitHub refuses a self-approval). Turn it on for the gate paths only
# when the team has a member who is not the author.
variable "security_team_enabled" {
  type        = bool
  default     = false
  description = "Make the security team. Needs an approved organization credential route; adds no member but Samuel."
}

resource "github_team" "security" {
  count       = var.security_team_enabled ? 1 : 0
  name        = "arcforgelabs-secops"
  description = "Only code owner of the Platform gate files (#1306 step 1h). Members are people; an agent never approves for it."
  privacy     = "closed"
}

resource "github_team_membership" "security_owner" {
  count    = var.security_team_enabled ? 1 : 0
  team_id  = github_team.security[0].id
  username = "IAMSamuelRodda"
  role     = "maintainer"
}

# A code owner needs write access to the repository.
resource "github_team_repository" "security_platform" {
  count      = var.security_team_enabled ? 1 : 0
  team_id    = github_team.security[0].id
  repository = "platform"
  permission = "push"
}

# OpenTofu test cannot run an import (the mock provider crashes), so the
# security-team test turns adoption off; a real plan or apply keeps it on.
variable "security_team_adopt" {
  type        = bool
  default     = true
  description = "Adopt the hand-made team with import blocks. Set false only in tofu test."
}

locals {
  security_team_import = var.security_team_enabled && var.security_team_adopt ? toset(["arcforgelabs-secops"]) : toset([])
}

import {
  for_each = local.security_team_import
  to       = github_team.security[0]
  id       = each.key
}

import {
  for_each = local.security_team_import
  to       = github_team_membership.security_owner[0]
  id       = "${each.key}:IAMSamuelRodda"
}

import {
  for_each = local.security_team_import
  to       = github_team_repository.security_platform[0]
  id       = "${each.key}:platform"
}
