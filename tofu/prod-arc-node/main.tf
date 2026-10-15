# prod-arc-node: the worker host for Arc (platform#6). It runs a stock
# OpenClaw node host, a hidden X display and Chromium, and pairs with Arc's
# Gateway on prod-arc-haven over the tailnet. It holds no secret except its
# own node pairing identity.
#
# Tailnet only: the Cloud Firewall drops every inbound packet from the
# internet, and the host joins the tailnet at first boot. Ansible
# (ansible/playbooks/agent-node.yml) configures it over the tailnet
# afterwards; OpenTofu does not configure the inside of the host.

# A one-off key to join the tailnet, tagged tag:agent-node. It is single use,
# pre-approved and expires after an hour. It is in the encrypted state and in
# the instance's Metadata user data; after first boot it is spent.
resource "tailscale_tailnet_key" "join" {
  reusable            = false
  ephemeral           = false
  preauthorized       = true
  expiry              = 3600
  tags                = ["tag:agent-node"]
  description         = "${var.label} first boot"
  recreate_if_invalid = "never"
}

resource "linode_instance" "node" {
  label  = var.label
  region = var.region
  type   = var.instance_type
  image  = var.image
  tags   = ["prod", "arc", "agent-node", "platform"]

  # No public SSH key: nobody signs in over the internet. Ansible uses
  # Tailscale SSH from tag:gateway; Samuel can use Tailscale SSH in check
  # mode. The root password is random and is not kept in state; the Linode
  # console (Lish) plus a password reset from the gateway is the break-glass
  # path.
  #
  # No Linode backups: the host keeps nothing worth restoring. A lost host is
  # rebuilt from this stack and the role, then paired again.
  backups_enabled = false

  # No private IPv4 address: the host reaches nothing in the Linode private
  # network.
  private_ip = false

  # Linode Disk Encryption: the node's pairing identity is at rest on this
  # disk.
  disk_encryption = "enabled"

  # The firewall is attached when the Linode is created, so the host is never
  # reachable from the internet, not even during first boot.
  firewall_id = linode_firewall.node.id

  metadata {
    user_data = base64encode(templatefile("${path.module}/cloud-init.yaml.tftpl", {
      hostname          = var.label
      tailscale_version = var.tailscale_version
      # Tailscale's package signing key, checked with gpg --show-keys before
      # the repo is trusted. Read from pkgs.tailscale.com (debian/trixie) on
      # 2026-10-15; the same key as the Ubuntu repo.
      tailscale_apt_key_fpr = "2596A99EAAB33821893C0A79458CA832957F5868" # gitleaks:allow (public key fingerprint)
      authkey               = tailscale_tailnet_key.join.key
    }))
  }

  lifecycle {
    # The join key is spent after first boot. A new key must not replace the
    # host and drop its pairing identity.
    ignore_changes = [metadata]
  }
}

# Inbound: drop everything. Tailscale needs no inbound port; it connects out
# and traverses NAT. The node host also needs none: it dials Arc's Gateway,
# and the Gateway sends browser and shell work back over that connection.
# Outbound stays open: apt, Tailscale, the Node.js and npm downloads, and the
# web pages that Arc's browser opens.
resource "linode_firewall" "node" {
  label           = "${var.label}-fw"
  tags            = ["prod", "arc", "agent-node", "platform"]
  inbound_policy  = "DROP"
  outbound_policy = "ACCEPT"
  # Attached through linode_instance.node.firewall_id, at create time.
}
