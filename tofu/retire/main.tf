# Retirement targets for the remaining Worker jobs.
# The five deleted Linodes were reconciled in #199 before source removal.

variable "state_passphrase" {
  type      = string
  sensitive = true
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
    workers = concat(
      [for w in values(cloudflare_workers_script.hooks) : w.script_name],
      [for w in values(cloudflare_workers_script.xero_connect) : w.script_name],
    )
    domains = concat(
      [for d in values(cloudflare_workers_custom_domain.hooks) : d.hostname],
      [for d in values(cloudflare_workers_custom_domain.xero_connect) : d.hostname],
    )
  }
}

# hooks.arcforge.au (Worker arcforge-sentry-clickup), a hand deploy from the
# retired Tools repo. Audit 11 Nov 2026: no route is part of an approved
# platform build; Samuel chose "Delete all now" on 11 Nov 2026 11:09 UTC.
# The delete also removes its Durable Object records. Ids come from
# apply/retire.env as TF_VAR_ values. They are not secret.
variable "cloudflare_account_id" {
  type        = string
  description = "Cloudflare account id. Empty: no Worker is imported."
  default     = ""
}

variable "hooks_zone_id" {
  type        = string
  description = "Zone id of arcforge.au, for the hooks.arcforge.au custom domain."
  default     = ""
}

variable "hooks_custom_domain_id" {
  type        = string
  description = "Id of the hooks.arcforge.au Worker custom domain. Empty: not imported."
  default     = ""
}

locals {
  # Both need the domain id, so a later connect.arcforge.au run with the
  # hooks id removed does not try to import a deleted Worker.
  hooks_worker = var.cloudflare_account_id == "" || var.hooks_custom_domain_id == "" ? toset([]) : toset(["arcforge-sentry-clickup"])
  hooks_domain = var.cloudflare_account_id == "" || var.hooks_custom_domain_id == "" ? toset([]) : toset([var.hooks_custom_domain_id])
}

import {
  for_each = local.hooks_worker
  to       = cloudflare_workers_script.hooks[each.key]
  id       = "${var.cloudflare_account_id}/${each.key}"
}

resource "cloudflare_workers_script" "hooks" {
  for_each    = local.hooks_worker
  account_id  = var.cloudflare_account_id
  script_name = each.key
  # The provider needs a body. ignore_changes keeps the live code as it is
  # until the destroy.
  content = "export default {}"

  lifecycle {
    ignore_changes = all
  }
}

import {
  for_each = local.hooks_domain
  to       = cloudflare_workers_custom_domain.hooks[each.key]
  id       = "${var.cloudflare_account_id}/${each.key}"
}

resource "cloudflare_workers_custom_domain" "hooks" {
  for_each   = local.hooks_domain
  account_id = var.cloudflare_account_id
  zone_id    = var.hooks_zone_id
  hostname   = "hooks.arcforge.au"
  service    = "arcforge-sentry-clickup"

  lifecycle {
    ignore_changes = all
    # The imported id must be this domain and this Worker, or the plan stops
    # before anything can be deleted.
    postcondition {
      condition     = self.hostname == "hooks.arcforge.au" && self.service == "arcforge-sentry-clickup" && self.zone_id == var.hooks_zone_id
      error_message = "hooks_custom_domain_id is not the hooks.arcforge.au domain of arcforge-sentry-clickup in the arcforge.au zone."
    }
  }
}

# connect.arcforge.au (Worker arcforge-xero-connect), a hand deploy from the
# retired Tools repo. It served only the shared Arc Forge Xero app. Samuel
# decided on 11 Nov 2026 that each customer uses their own Xero app; the Xero
# plugin no longer calls it. The delete also removes its
# Durable Object records (installation approvals). Its own id gates the
# import, so a hooks run with cloudflare_account_id set does not import it.
variable "xero_connect_custom_domain_id" {
  type        = string
  description = "Id of the connect.arcforge.au Worker custom domain. Empty: the connect Worker is not imported."
  default     = ""
}

locals {
  xero_connect_worker = var.cloudflare_account_id == "" || var.xero_connect_custom_domain_id == "" ? toset([]) : toset(["arcforge-xero-connect"])
  xero_connect_domain = var.cloudflare_account_id == "" || var.xero_connect_custom_domain_id == "" ? toset([]) : toset([var.xero_connect_custom_domain_id])
}

import {
  for_each = local.xero_connect_worker
  to       = cloudflare_workers_script.xero_connect[each.key]
  id       = "${var.cloudflare_account_id}/${each.key}"
}

resource "cloudflare_workers_script" "xero_connect" {
  for_each    = local.xero_connect_worker
  account_id  = var.cloudflare_account_id
  script_name = each.key
  content     = "export default {}"

  lifecycle {
    ignore_changes = all
  }
}

import {
  for_each = local.xero_connect_domain
  to       = cloudflare_workers_custom_domain.xero_connect[each.key]
  id       = "${var.cloudflare_account_id}/${each.key}"
}

resource "cloudflare_workers_custom_domain" "xero_connect" {
  for_each   = local.xero_connect_domain
  account_id = var.cloudflare_account_id
  zone_id    = var.hooks_zone_id
  hostname   = "connect.arcforge.au"
  service    = "arcforge-xero-connect"

  lifecycle {
    ignore_changes = all
    postcondition {
      condition     = self.hostname == "connect.arcforge.au" && self.service == "arcforge-xero-connect" && self.zone_id == var.hooks_zone_id
      error_message = "xero_connect_custom_domain_id is not the connect.arcforge.au domain of arcforge-xero-connect in the arcforge.au zone."
    }
  }
}
