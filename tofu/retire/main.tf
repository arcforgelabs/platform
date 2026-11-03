# Deletes by code (platform#199, rule 2). Samuel chose "Delete both now" on
# 26 Oct 2026 14:33 for prod-golden and the old hub backups bucket.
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

variable "work_vultr_id" {
  type        = string
  description = "Vultr instance id of prod-forge-work, the idle hand-built work Gateway (#511). Empty: nothing to import."
  default     = ""
}

# Not secret, so the id is a default here: an operator cannot edit
# apply/retire.env (docs/gateway-access.md, route 1).
variable "monitoring_linode_id" {
  type        = string
  description = "Linode id of prod-monitoring (#155). Empty: nothing to import."
  default     = "93464052"
}

variable "hub_bucket_id" {
  type        = string
  description = "B2 bucket id of the old hub backups. Empty: nothing to import."
  default     = ""
}

variable "hub_bucket_name" {
  type    = string
  default = ""
}

locals {
  golden   = var.golden_linode_id == "" ? toset([]) : toset([var.golden_linode_id])
  postgres = var.postgres_linode_id == "" ? toset([]) : toset([var.postgres_linode_id])
  work     = var.work_vultr_id == "" ? toset([]) : toset([var.work_vultr_id])
  monitor  = var.monitoring_linode_id == "" ? toset([]) : toset([var.monitoring_linode_id])
  hub      = var.hub_bucket_id == "" ? {} : { (var.hub_bucket_id) = var.hub_bucket_name }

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

# Samuel, 1 Nov 2026 (#511): "delete the box for now", no backup, because a
# later work Gateway is rebuilt from tofu/work-gateway anyway.
import {
  for_each = local.work
  to       = vultr_instance.work[each.key]
  id       = each.key
}

resource "vultr_instance" "work" {
  for_each = local.work
  label    = "prod-forge-work"
  region   = "syd"
  plan     = "vx1-g-4c-16g-240s"

  lifecycle {
    ignore_changes = all
  }
}

# prod-monitoring (#155): Grafana Cloud carries its alerts and checks (Deploy
# #436), and RustDesk runs direct over the tailnet (#173). Samuel chose to
# finish this clean-up on 3 Nov 2026. No data is kept. Linode keeps a volume
# when its instance is deleted, so the 100 GB volume is found by the Linode it
# is attached to and deleted on its own.
import {
  for_each = local.monitor
  to       = linode_instance.monitoring[each.key]
  id       = each.key
}

resource "linode_instance" "monitoring" {
  for_each = local.monitor
  label    = "prod-monitoring"
  region   = "ap-southeast"

  lifecycle {
    ignore_changes = all
  }
}

data "linode_volumes" "monitoring" {
  for_each = local.monitor

  filter {
    name   = "linode_id"
    values = [each.key]
  }
}

locals {
  monitoring_volumes = toset(flatten([
    for d in values(data.linode_volumes.monitoring) : [for v in d.volumes : tostring(v.id)]
  ]))
}

import {
  for_each = local.monitoring_volumes
  to       = linode_volume.monitoring[each.key]
  id       = each.key
}

resource "linode_volume" "monitoring" {
  for_each = local.monitoring_volumes
  label    = "prod-monitoring"
  region   = "ap-southeast"

  lifecycle {
    ignore_changes = all
  }
}

import {
  for_each = local.hub
  to       = b2_bucket.hub[each.key]
  id       = each.key
}

# B2 deletes a bucket only when it is empty. The rule hides every file a day
# after upload and deletes it a day after hiding, so B2 itself shreds the
# backups; the bucket is destroyed after that (README.md, step 4).
resource "b2_bucket" "hub" {
  for_each    = local.hub
  bucket_name = each.value
  bucket_type = "allPrivate"

  lifecycle_rules {
    file_name_prefix              = ""
    days_from_uploading_to_hiding = 1
    days_from_hiding_to_deleting  = 1
  }

  lifecycle {
    ignore_changes = [bucket_info, cors_rules, default_server_side_encryption, file_lock_configuration]
  }
}

check "hub_name_given" {
  assert {
    condition     = var.hub_bucket_id == "" || var.hub_bucket_name != ""
    error_message = "hub_bucket_name is needed with hub_bucket_id."
  }
}

output "retiring" {
  value = {
    golden   = [for i in values(linode_instance.golden) : { id = i.id, label = i.label }]
    postgres = [for i in values(linode_instance.postgres) : { id = i.id, label = i.label }]
    unknown  = [for i in values(linode_instance.unknown) : { id = i.id, label = i.label }]
    work     = [for i in values(vultr_instance.work) : { id = i.id, label = i.label }]
    monitor  = [for i in values(linode_instance.monitoring) : { id = i.id, label = i.label }]
    volumes  = [for v in values(linode_volume.monitoring) : { id = v.id, label = v.label, size = v.size }]
    hub      = [for b in values(b2_bucket.hub) : { id = b.bucket_id, name = b.bucket_name }]
  }
}
