variable "support_ssh_roster_file" {
  type        = string
  default     = "../../customers/support-ssh.json"
  description = "Reviewed customer SSH pilot box list. Mock plans use a fixture file."
}

variable "support_ssh_members" {
  type        = list(string)
  default     = []
  nullable    = false
  sensitive   = true
  description = "Canonical verified Arc Forge staff sign-ins, supplied by the customers deployment credential owner."
  validation {
    condition = length(var.support_ssh_members) == length(distinct(var.support_ssh_members)) && length(var.support_ssh_members) <= 100 && alltrue([
      for email in var.support_ssh_members : can(regex("^[a-z0-9][a-z0-9._+-]{0,63}@arcforge[.]au$", email))
    ])
    error_message = "Supply at most 100 distinct canonical Arc Forge sign-ins for SSH support."
  }
}

locals {
  support_ssh_roster = jsondecode(file(var.support_ssh_roster_file))
  support_ssh_boxes  = toset(local.support_ssh_roster.boxes)
  support_ssh_name   = "Arc Forge staff SSH support"
  support_ssh_host   = "support-ssh-auth.${var.zone_name}"

  support_ssh_enabled = length(local.support_ssh_boxes) > 0
  support_ssh_group_id = !local.support_ssh_enabled ? null : (
    local.shared ? cloudflare_zero_trust_access_group.ssh_support[0].id :
    one(flatten([for groups in data.cloudflare_zero_trust_access_groups.ssh_support : [for group in groups.result : group.id if group.name == local.support_ssh_name]]))
  )
}

resource "cloudflare_zero_trust_access_group" "ssh_support" {
  count = local.shared && local.support_ssh_enabled ? 1 : 0

  account_id = var.account_id
  name       = local.support_ssh_name
  # Keep the group ID when the last member is removed. The reserved
  # address cannot be a verified Arc Forge identity. The Worker denies all.
  include = [for email in coalescelist(var.support_ssh_members, ["disabled@support-ssh.invalid"]) : { email = { email = email } }]
}

data "cloudflare_zero_trust_access_groups" "ssh_support" {
  count = !local.shared && contains(local.support_ssh_boxes, local.own_box) && local.support_ssh_enabled ? 1 : 0

  account_id = var.account_id
  name       = local.support_ssh_name

  lifecycle {
    postcondition {
      condition     = length([for group in self.result : group.id if group.name == local.support_ssh_name]) == 1
      error_message = "Apply the shared customer SSH support group before applying the pilot box."
    }
  }
}

resource "random_bytes" "support_ssh_lookup" {
  for_each = local.shared ? local.support_ssh_boxes : toset([])

  length = 32
}

resource "cloudflare_workers_script" "support_ssh" {
  count = local.shared && length(local.support_ssh_boxes) > 0 ? 1 : 0

  account_id         = var.account_id
  script_name        = "arcforge-customer-support-ssh"
  content_file       = "${path.module}/support-ssh.mjs"
  content_sha256     = filesha256("${path.module}/support-ssh.mjs")
  main_module        = "support-ssh.mjs"
  compatibility_date = "2026-10-01"

  bindings = [
    { type = "plain_text", name = "LOOKUP_HASHES", text = jsonencode({
      for box, token in random_bytes.support_ssh_lookup : box => sha256(token.hex)
    }) },
    { type = "secret_text", name = "MEMBERS", text = jsonencode(var.support_ssh_members) },
  ]
}

resource "cloudflare_workers_custom_domain" "support_ssh" {
  count = length(cloudflare_workers_script.support_ssh)

  account_id = var.account_id
  zone_id    = data.cloudflare_zone.space.zone_id
  hostname   = local.support_ssh_host
  service    = cloudflare_workers_script.support_ssh[0].script_name
}

output "support_ssh_lookup" {
  sensitive = true
  value = {
    for box, token in random_bytes.support_ssh_lookup : box => {
      hostname = cloudflare_workers_custom_domain.support_ssh[0].hostname
      token    = token.hex
    }
  }
}
