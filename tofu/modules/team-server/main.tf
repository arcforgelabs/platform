# One team server: a customer box on one bare metal host.
# The edge is the same as modules/customer-gateway (names, tunnel, Access,
# bucket): keep the module call below in step with customer-gateway/edge.tf.
# Only the host differs. It is its own module because a host address in
# modules/customer-gateway must not move (platform-tofu destroy-target and
# the order runner name it).
locals {
  box_id          = coalesce(var.box_id, var.client_id)
  host            = "prod-gw-${local.box_id}-${var.instance}"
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

module "edge" {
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
# The Vultr provider cannot attach a firewall group to bare metal (no
# firewall_group_id in 2.33.2). The host firewall (nftables in first boot,
# policy drop, no inbound rule at all) is the only inbound guard. Accepted
# edge case: the public address is open from first power-on until cloud-init
# loads nftables (seconds; only stock sshd with key-only sign-in is up).
# mdisk_mode mirrors the two NVMe disks (RAID 1). The provider default is
# "none": one disk fault would then lose the team's state.
moved {
  from = vultr_bare_metal_server.gateway
  to   = vultr_bare_metal_server.gateway[0]
}

resource "vultr_bare_metal_server" "gateway" {
  count = var.archived ? 0 : 1

  label    = local.host
  hostname = local.host
  region   = var.region
  plan     = var.plan
  os_id    = var.os_id
  # The same tags as a customer Linode: client: is the account.
  tags             = concat(["customer", "env:prod", "role:gw", "client:${var.client_id}"], local.box_id == var.client_id ? [] : ["box:${local.box_id}"])
  enable_ipv6      = false
  activation_email = false
  mdisk_mode       = "raid1"

  user_data = templatefile("${path.module}/cloud-init.yaml.tftpl", {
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
    # replace the host and the team's state. On bare metal an os_id change
    # is an in-place PATCH that wipes the disks (provider 2.33.2 Update).
    # A new OS is the next instance beside this one.
    ignore_changes = [user_data, os_id]
  }
}
