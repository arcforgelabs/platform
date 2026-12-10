# The old Linode was hand-built. Adopt its four edge resources plus its tunnel
# only for the attended retirement. The A2A Access app has its own state.
variable "haven_edge_zone_id" {
  type        = string
  default     = ""
  description = "Opt in to adopting old Haven's edge in the arcforge.au zone."

  validation {
    condition     = contains(["", "1af9a25123ee826ec7cada8aa2016376"], var.haven_edge_zone_id)
    error_message = "Old Haven retirement requires the exact arcforge.au zone."
  }
}

locals {
  haven_edge_account = "fdc03af65091401927c0557d895df743"
  haven_edge_tunnel  = "6c4d04ef-1c4f-4143-ada8-acbfb646915a"
  haven_edge_content = "${local.haven_edge_tunnel}.cfargotunnel.com"
  haven_edge_enabled = var.haven_edge_zone_id != ""
  haven_edge_names   = toset(["team.arcforge.au", "widgets.arcforge.au"])
  haven_edge_apps = {
    team = {
      domain = "team.arcforge.au"
      id     = "fff724bc-6c51-4de4-be7b-abf05afa2a69"
    }
    hooks = {
      domain = "team.arcforge.au/hooks/agent"
      id     = "ddfe33a9-9694-447e-a8c4-425c96007c64"
    }
  }
  haven_edge_dns = {
    for record in try(data.cloudflare_dns_records.haven[0].result, []) :
    record.name => record.id if contains(local.haven_edge_names, record.name) && record.type == "CNAME"
  }
}

data "cloudflare_dns_records" "haven" {
  count     = local.haven_edge_enabled ? 1 : 0
  zone_id   = var.haven_edge_zone_id
  content   = { exact = local.haven_edge_content }
  max_items = 50
}

import {
  for_each = local.haven_edge_dns
  to       = cloudflare_dns_record.haven[each.key]
  id       = "${var.haven_edge_zone_id}/${each.value}"
}

resource "cloudflare_dns_record" "haven" {
  for_each = local.haven_edge_dns
  zone_id  = var.haven_edge_zone_id
  name     = each.key
  type     = "CNAME"
  content  = local.haven_edge_content
  proxied  = true
  ttl      = 1

  lifecycle {
    ignore_changes = all

    postcondition {
      condition     = self.id == each.value && self.name == each.key && self.type == "CNAME" && self.content == local.haven_edge_content
      error_message = "The imported DNS record is not an expected alias for old Haven's tunnel."
    }
  }
}

import {
  for_each = local.haven_edge_enabled ? local.haven_edge_apps : {}
  to       = cloudflare_zero_trust_access_application.haven[each.key]
  id       = "accounts/${local.haven_edge_account}/${each.value.id}"
}

resource "cloudflare_zero_trust_access_application" "haven" {
  for_each   = local.haven_edge_enabled ? local.haven_edge_apps : {}
  account_id = local.haven_edge_account
  domain     = each.value.domain
  type       = "self_hosted"
  name       = each.key

  lifecycle {
    ignore_changes = all

    postcondition {
      condition = (
        self.id == each.value.id && self.type == "self_hosted" && self.domain == each.value.domain &&
        alltrue([for destination in coalesce(self.destinations, []) : destination.type == "public" && destination.uri == each.value.domain]) &&
        alltrue([for domain in coalesce(self.self_hosted_domains, []) : domain == each.value.domain])
      )
      error_message = "The imported Access app does not cover only the expected old Haven hostname and path."
    }
  }
}

import {
  for_each = local.haven_edge_enabled ? toset([local.haven_edge_tunnel]) : toset([])
  to       = cloudflare_zero_trust_tunnel_cloudflared.haven[each.key]
  id       = "${local.haven_edge_account}/${each.key}"
}

resource "cloudflare_zero_trust_tunnel_cloudflared" "haven" {
  for_each   = local.haven_edge_enabled ? toset([local.haven_edge_tunnel]) : toset([])
  account_id = local.haven_edge_account
  name       = "arcforge-team-openclaw"

  lifecycle {
    ignore_changes = all

    precondition {
      condition = alltrue([
        for record in data.cloudflare_dns_records.haven[0].result :
        contains(local.haven_edge_names, record.name) && record.type == "CNAME"
      ])
      error_message = "An unexpected DNS record points to old Haven's tunnel."
    }

    postcondition {
      condition     = self.id == each.key && self.name == "arcforge-team-openclaw" && self.status == "down"
      error_message = "The imported tunnel is not the original, disconnected Haven tunnel."
    }
  }
}
