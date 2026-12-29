# One team cloud box: a customer box on one Vultr cloud instance with an NVMe
# block volume for worktrees (catalogue build team-cloud, plan Team).
# The edge is the same as modules/customer-gateway (names, tunnel, Access,
# bucket): keep the module call below in step with customer-gateway/edge.tf.
# Only the host differs. It is its own module because a host address in
# modules/customer-gateway must not move (platform-tofu destroy-target and
# the order runner name it).
locals {
  box_id = coalesce(var.box_id, var.client_id)
  # Reef 02 already exists at the root. Keep 01's volume at its original
  # address. Never turn the new customer inventory into a second 02 here.
  reef            = local.box_id == "cw42km"
  host            = local.reef ? "prod-gw-cw42km-01" : "prod-gw-${local.box_id}-${var.instance}"
  hostname        = "${local.box_id}.${var.zone_name}"
  widget_hostname = "${local.box_id}-widgets.${var.zone_name}"
  ssh_hostname    = "${local.box_id}-ssh.${var.zone_name}"
  hooks_hostname  = var.hooks_host || var.hubspot ? "${local.box_id}-hooks.${var.zone_name}" : ""
  # One webhook path for each supplier plugin that is on (gateway-edge hook_routes).
  hook_routes = var.hubspot ? ["hubspot"] : []
}

resource "random_bytes" "tunnel_secret" {
  length = 32
}

variable "reef_detach_only" {
  type    = bool
  default = false
}

variable "reef_service_tunnel" {
  type    = string
  default = null
}

module "edge" {
  reef_service_tunnel    = var.reef_service_tunnel
  source                 = "../gateway-edge"
  name                   = local.box_id
  hostname               = local.hostname
  widget_hostname        = local.widget_hostname
  ssh_hostname           = local.ssh_hostname
  hooks_hostname         = local.hooks_hostname
  hook_routes            = local.hook_routes
  token_from_secret      = true
  tunnel_secret          = random_bytes.tunnel_secret.base64
  build_service_token_id = var.build_service_token_id
  support_until          = var.support_until
  ssh_named_support      = var.ssh_named_support
  ssh_support_email      = var.ssh_support_email
  # Connect a computer: the OpenClaw desktop app passes Access with the
  # person's WARP sign-in (tofu/keycloak warp.tf), as customer-gateway/edge.tf.
  allow_warp           = true
  tunnel_name          = "${local.box_id}-gw"
  backup_bucket        = "${local.box_id}-gw-backups"
  dns_comment          = "${local.box_id} OpenClaw, tofu/customers"
  staff_email_domain   = var.staff_email_domain
  staff_emails         = var.staff_emails
  account_claim        = var.login == "arcforge" ? var.client_id : ""
  ssh_group_support    = var.ssh_group_support
  ssh_support_group    = var.ssh_support_group
  support_group_id     = var.support_group_id
  account_id           = var.account_id
  zone_id              = var.zone_id
  team_name            = var.team_name
  identity_provider_id = var.identity_provider_id
}

# No tailnet: the tunnel starts at first boot and is the only
# way in, for the team and for the gateway's build runs alike.
#
# A firewall group with no rule drops all inbound traffic before the host
# sees it; the host firewall (nftables in first boot, policy drop) is the
# second guard.
resource "vultr_firewall_group" "gateway" {
  lifecycle {
    enabled = !local.reef || var.reef_detach_only
  }
  description = "${local.host}: no inbound rule (tofu/customers)"
}

resource "vultr_instance" "gateway" {
  label             = local.host
  hostname          = local.host
  region            = var.region
  plan              = local.reef ? "vx1-m-2c-16g-120s" : var.plan
  os_id             = var.os_id
  firewall_group_id = vultr_firewall_group.gateway.id
  # The same tags as a customer Linode: client: is the account.
  tags             = concat(["customer", "env:prod", "role:gw", "client:${var.client_id}"], local.box_id == var.client_id ? [] : ["box:${local.box_id}"])
  enable_ipv6      = false
  backups          = "disabled"
  activation_email = false

  user_data = templatefile("${path.module}/../team-server/cloud-init.yaml.tftpl", {
    hostname               = local.host
    gateway_ssh_public_key = trimspace(var.gateway_ssh_public_key)
    cloudflare_apt_key_fpr = "CC94B39C77AE7342A68B89628A682D308D4E5E73" # gitleaks:allow (public key fingerprint)
    tunnel_token           = module.edge.host_secrets.tunnel_token
    # One source with the Linode host and the openclaw-gateway role.
    metadata_guard      = trimspace(file("${path.module}/../gateway-host/metadata-guard.nft"))
    metadata_guard_unit = trimspace(file("${path.module}/../gateway-host/arcforge-metadata-guard.service"))
  })

  lifecycle {
    # The first-boot tunnel token is read once: a new value must never
    # replace the host and the team's state. A new OS is the next instance
    # beside this one. A bigger plan is an in-place resize (Vultr: up only).
    enabled        = !local.reef || var.reef_detach_only
    ignore_changes = [user_data, os_id]
  }
}

# The worktree disk: an NVMe block volume, empty at attach. The
# openclaw-gateway role makes it the Btrfs mount /srv/openclaw-worktrees
# (tasks/team-layout.yml, layout "block-volume"). State stays on root (ext4).
resource "vultr_block_storage" "worktrees" {
  label      = "${local.host}-worktrees"
  region     = var.region
  size_gb    = var.worktrees_gb
  block_type = "high_perf"
  # The provider treats null as computed. An explicit empty ID detaches
  # the original work disk without rebooting the fenced source.
  attached_to_instance = local.reef ? "" : vultr_instance.gateway.id
  live                 = true
}
