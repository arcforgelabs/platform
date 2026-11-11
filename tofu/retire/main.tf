# Deletes by code (platform#199, rule 2). Samuel chose "Delete both now" on
# 26 Oct 2026 14:33 for prod-golden. The former backup bucket is no longer managed.
# prod-forge-postgres is master order step 3.4 (#215); its destroy waits for
# Samuel's go on its own Deploy record.
#
# A hand build is taken into this stack only to be destroyed: import, then
# `tofu destroy`. The state then shows what was deleted and when, and the
# Deploy record names the commit. ignore_changes = all: an import must never
# turn into a change or a replacement. Steps in README.md.

variable "state_passphrase" {
  type      = string
  sensitive = true
}

# Ids come from apply/retire.env as TF_VAR_ values. They are not secret.
variable "golden_linode_id" {
  type        = string
  description = "Linode id of prod-golden. Empty: nothing to import."
  default     = ""
}

variable "postgres_linode_id" {
  type        = string
  description = "Linode id of prod-forge-postgres (#215 step 3.4). Empty: nothing to import."
  default     = ""
}

variable "login_test_linode_id" {
  type        = string
  description = "Linode id of login-test (no known purpose). Empty: nothing to import."
  default     = ""
}

variable "operator_agent_linode_id" {
  type        = string
  description = "Linode id of operator-agent (no known purpose). Empty: nothing to import."
  default     = ""
}

variable "old_gateway_linode_id" {
  type        = string
  description = "Linode id of the old prod-forge-gateway (swap step 7, #150). Empty: nothing to import."
  default     = ""
}

locals {
  golden   = var.golden_linode_id == "" ? toset([]) : toset([var.golden_linode_id])
  postgres = var.postgres_linode_id == "" ? toset([]) : toset([var.postgres_linode_id])

  # Samuel chose "Delete both" for these two on 27 Oct 2026 05:15.
  unknown = merge(
    var.login_test_linode_id == "" ? {} : { (var.login_test_linode_id) = "login-test" },
    var.operator_agent_linode_id == "" ? {} : { (var.operator_agent_linode_id) = "operator-agent" },
    # Swap step 7 (#150): the old host, replaced by prod-forge-gateway-next.
    var.old_gateway_linode_id == "" ? {} : { (var.old_gateway_linode_id) = "prod-forge-gateway" },
  )
}

import {
  for_each = local.golden
  to       = linode_instance.golden[each.key]
  id       = each.key
}

resource "linode_instance" "golden" {
  for_each = local.golden
  label    = "prod-golden"
  region   = "ap-southeast"

  lifecycle {
    ignore_changes = all
  }
}

import {
  for_each = local.postgres
  to       = linode_instance.postgres[each.key]
  id       = each.key
}

resource "linode_instance" "postgres" {
  for_each = local.postgres
  label    = "prod-forge-postgres"
  region   = "ap-southeast"

  lifecycle {
    ignore_changes = all
  }
}

import {
  for_each = local.unknown
  to       = linode_instance.unknown[each.key]
  id       = each.key
}

resource "linode_instance" "unknown" {
  for_each = local.unknown
  label    = each.value
  region   = "ap-southeast"

  lifecycle {
    ignore_changes = all
  }
}

# Preserve the remote bucket if this legacy address remains in state.
# Any state change still needs the stack's separate Deploy record.
removed {
  from = b2_bucket.hub
  lifecycle {
    destroy = false
  }
}

output "retiring" {
  value = {
    golden   = [for i in values(linode_instance.golden) : { id = i.id, label = i.label }]
    postgres = [for i in values(linode_instance.postgres) : { id = i.id, label = i.label }]
    unknown  = [for i in values(linode_instance.unknown) : { id = i.id, label = i.label }]
  }
}
