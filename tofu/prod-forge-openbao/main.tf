# prod-forge-openbao: one OpenBao, alone on its own Linode (platform#25,
# business#85). Tailnet only: the Cloud Firewall drops every inbound packet
# from the internet, and the host joins the tailnet at first boot. Ansible
# (ansible/playbooks/openbao.yml) configures it over the tailnet afterwards;
# OpenTofu does not configure the inside of the host.

locals {
  # Tailscale's package signing key, checked with gpg --show-keys before the
  # repo is trusted. Read from pkgs.tailscale.com on 2026-10-14.
  tailscale_apt_key_fpr = "2596A99EAAB33821893C0A79458CA832957F5868" # gitleaks:allow (public key fingerprint)

  # Additional voters exist only in the production default workspace. Five
  # voters in all, as the OpenBao docs recommend: two can stop at once.
  raft_nodes = terraform.workspace == "default" && var.label == "prod-forge-openbao" ? toset(["prod-forge-openbao-2", "prod-forge-openbao-3", "prod-forge-openbao-4", "prod-forge-openbao-5"]) : toset([])

  # The transit unseal box exists once, for the live cluster only. The
  # restore-drill workspace (label prod-forge-openbao-drill) never makes one.
  unseal = var.label == "prod-forge-openbao" && var.unseal_box ? toset(["prod-forge-openbao-unseal"]) : toset([])
}

# A one-off key to join the tailnet, tagged tag:openbao. It is single use,
# pre-approved and expires after an hour. It is in the encrypted state and in
# the instance's Metadata user data; after first boot it is spent.
resource "tailscale_tailnet_key" "join" {
  reusable            = false
  ephemeral           = false
  preauthorized       = true
  expiry              = 3600
  tags                = [var.label == "prod-forge-openbao-drill" ? "tag:openbao-drill" : "tag:openbao"]
  description         = "${var.label} first boot"
  recreate_if_invalid = "never"
}

resource "linode_instance" "openbao" {
  label  = var.label
  region = var.region
  type   = var.instance_type
  image  = var.image
  tags   = ["prod", "openbao", "platform"]

  # No swap: OpenBao does not lock memory, so secrets must never be paged to
  # disk. Linode still makes a 512 MB swap disk at create (seen on this host
  # and the drill host, platform#543), so the openbao role turns swap off and
  # masks swap.target; swap_size is ignored below so state stops drifting.
  swap_size = 0

  # The Linode provider needs authorized_keys or root_pass with an image. So
  # root gets the gateway's deploy key, the same one cloud-init lets in: no
  # new door. Nobody signs in over the internet: the firewall drops all
  # inbound, and Ansible uses normal SSH over the tailnet only (no Tailscale
  # SSH, security#11). root_pass is not set: Linode makes a random one that
  # is not kept in state; the Linode console (Lish) plus a password reset
  # from the gateway is the break-glass path.
  authorized_keys = [trimspace(var.gateway_ssh_public_key)]

  backups_enabled = false # Raft snapshots go to R2 every hour instead.

  # The firewall is attached when the Linode is created, so the host is never
  # reachable from the internet, not even during first boot.
  firewall_id = linode_firewall.openbao.id

  metadata {
    user_data = base64encode(templatefile("${path.module}/cloud-init.yaml.tftpl", {
      hostname               = var.label
      tailscale_version      = var.tailscale_version
      tailscale_apt_key_fpr  = local.tailscale_apt_key_fpr
      authkey                = tailscale_tailnet_key.join.key
      gateway_ssh_public_key = var.gateway_ssh_public_key
      tag                    = var.label == "prod-forge-openbao-drill" ? "tag:openbao-drill" : "tag:openbao"
    }))
  }

  lifecycle {
    # The join key is spent after first boot. A new key must never replace
    # the host and its Raft data. authorized_keys matters only when the host
    # is built; a change to it would replace the host, so it is ignored.
    # swap_size: see above; the role, not Linode, keeps swap off.
    ignore_changes = [metadata, authorized_keys, swap_size]
  }
}

# Inbound: drop everything. Tailscale needs no inbound port; it connects out
# and traverses NAT. Outbound stays open for apt, Tailscale, the OpenBao
# release download and R2.
resource "linode_firewall" "openbao" {
  label           = "${var.label}-fw"
  tags            = ["prod", "openbao", "platform"]
  inbound_policy  = "DROP"
  outbound_policy = "ACCEPT"
  # Attached through linode_instance.openbao.firewall_id, at create time.
}

# The transit unseal box (platform#675, #193 point 3): its own OpenBao with a
# Shamir seal whose one share is encrypted to the three YubiKeys. It holds one
# transit key that seals the main OpenBao, and nothing else. Same shape as the
# main host: its own firewall that drops all inbound, a single-use join key,
# the gateway's deploy key, no swap, no Linode backups (its Raft snapshot goes
# to R2 every hour, like the main host's).
resource "tailscale_tailnet_key" "unseal" {
  for_each = local.unseal

  reusable            = false
  ephemeral           = false
  preauthorized       = true
  expiry              = 3600
  tags                = ["tag:openbao-unseal"]
  description         = "${each.key} first boot"
  recreate_if_invalid = "never"
}

resource "linode_instance" "unseal" {
  for_each = local.unseal

  label  = each.key
  region = var.region
  type   = var.unseal_instance_type
  image  = var.image
  tags   = ["prod", "openbao", "platform"]

  swap_size       = 0
  authorized_keys = [trimspace(var.gateway_ssh_public_key)]
  backups_enabled = false
  firewall_id     = linode_firewall.unseal[each.key].id

  metadata {
    user_data = base64encode(templatefile("${path.module}/cloud-init.yaml.tftpl", {
      hostname               = each.key
      tailscale_version      = var.tailscale_version
      tailscale_apt_key_fpr  = local.tailscale_apt_key_fpr
      authkey                = tailscale_tailnet_key.unseal[each.key].key
      gateway_ssh_public_key = var.gateway_ssh_public_key
      tag                    = "tag:openbao-unseal"
    }))
  }

  lifecycle {
    # Same reasons as the main host: a spent join key or a new deploy key
    # must never replace the box and its transit key.
    ignore_changes = [metadata, authorized_keys, swap_size]
  }
}

resource "linode_firewall" "unseal" {
  for_each = local.unseal

  label           = "${each.key}-fw"
  tags            = ["prod", "openbao", "platform"]
  inbound_policy  = "DROP"
  outbound_policy = "ACCEPT"
}

# Additional voters: boxes only; Ansible joins them with transit seal.
# Existing main/unseal resource addresses stay unchanged.
resource "tailscale_tailnet_key" "raft_node" {
  for_each = local.raft_nodes

  reusable            = false
  ephemeral           = false
  preauthorized       = true
  expiry              = 3600
  tags                = ["tag:openbao"]
  description         = "${each.key} first boot"
  recreate_if_invalid = "never"
}

resource "linode_instance" "raft_node" {
  for_each = local.raft_nodes

  label  = each.key
  region = var.region
  type   = var.instance_type
  image  = var.image
  tags   = ["prod", "openbao", "platform"]

  swap_size       = 0
  authorized_keys = [trimspace(var.gateway_ssh_public_key)]
  backups_enabled = false
  firewall_id     = linode_firewall.raft_node[each.key].id

  metadata {
    user_data = base64encode(templatefile("${path.module}/cloud-init.yaml.tftpl", {
      hostname               = each.key
      tailscale_version      = var.tailscale_version
      tailscale_apt_key_fpr  = local.tailscale_apt_key_fpr
      authkey                = tailscale_tailnet_key.raft_node[each.key].key
      gateway_ssh_public_key = var.gateway_ssh_public_key
      tag                    = "tag:openbao"
    }))
  }

  lifecycle {
    # Same reasons as the main host: a spent join key or a new deploy key
    # must never replace the node and its Raft data.
    ignore_changes = [metadata, authorized_keys, swap_size]
  }
}

resource "linode_firewall" "raft_node" {
  for_each = local.raft_nodes

  label           = "${each.key}-fw"
  tags            = ["prod", "openbao", "platform"]
  inbound_policy  = "DROP"
  outbound_policy = "ACCEPT"
}
