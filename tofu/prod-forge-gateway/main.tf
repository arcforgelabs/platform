# prod-forge-gateway, built from code (platform#150, #199). It replaces the
# hand-built Linode 95292482. The old gateway applies this stack, so provider
# writes still come only from a gateway. Nothing old is copied across: every
# key is made new on this host, then the old host is destroyed.
#
# Tailnet only: the Cloud Firewall drops every inbound packet from the
# internet, and nftables drops everything but the tailnet. One SSH door:
# OpenSSH on tailscale0 with a key, no Tailscale SSH (security#11, #194).
# Ansible (ansible/playbooks/gateway-runner.yml) sets up the inside.

# A one-off key to join the tailnet, tagged tag:gateway, so the tailnet
# policy treats this host as the gateway. Single use, pre-approved, one hour.
# It is in the encrypted state and in the Metadata user data; after first
# boot it is spent.
resource "tailscale_tailnet_key" "join" {
  reusable            = false
  ephemeral           = false
  preauthorized       = true
  expiry              = 3600
  tags                = ["tag:gateway"]
  description         = "${var.label} first boot"
  recreate_if_invalid = "never"

  # The key is spent after first boot. A new label must not make a new key.
  lifecycle {
    ignore_changes = [description]
  }
}

resource "linode_instance" "gateway" {
  label  = var.label
  region = var.region
  type   = var.instance_type
  image  = var.image
  tags   = ["prod", "gateway", "platform"]

  # The Linode provider needs authorized_keys or root_pass with an image. So
  # root gets the old gateway's deploy key, the same one cloud-init lets in:
  # no new door. Nobody reaches it from the internet: the firewall drops all
  # inbound; host nftables limits SSH to the tailnet. root_pass is omitted:
  # do not assume a recoverable password exists in state. The pinned
  # provider hashes configured input; omitted-password API behaviour and
  # live root status remain unconfirmed (#450). Console access is not proof;
  # see docs/gateway-audit-recovery.md before choosing a reset or rebuild.
  authorized_keys = var.gateway_ssh_public_key == "" ? null : [trimspace(var.gateway_ssh_public_key)]

  # No Linode backups: this host holds every stack's keys and the SOPS age
  # key, and a backup would copy them out of our hands. Rebuild from this
  # stack plus a sealed recovery kit is design intent (VISION.md), not a
  # proven drill or evidence that a complete kit is available.
  backups_enabled = false

  # Attached at create time, so the host is never reachable from the
  # internet, not even during first boot.
  firewall_id = linode_firewall.gateway.id

  metadata {
    user_data = base64encode(templatefile("${path.module}/cloud-init.yaml.tftpl", {
      hostname          = var.label
      tailscale_version = var.tailscale_version
      # Tailscale's package signing key, checked with gpg --show-keys before
      # the repo is trusted. Read from pkgs.tailscale.com on 2026-10-14.
      tailscale_apt_key_fpr  = "2596A99EAAB33821893C0A79458CA832957F5868" # gitleaks:allow (public key fingerprint)
      authkey                = tailscale_tailnet_key.join.key
      gateway_ssh_public_key = var.gateway_ssh_public_key
    }))
  }

  lifecycle {
    # The join key is spent after first boot. A new key must never replace
    # the host. authorized_keys matters only when the host is built; a
    # change to it would replace the host, so it is ignored after that.
    ignore_changes = [metadata, authorized_keys]
  }
}

# Inbound: drop everything. Tailscale needs no inbound port. Outbound stays
# open: GitHub, the OpenTofu registry and the provider APIs have no fixed
# address list.
resource "linode_firewall" "gateway" {
  label           = "${var.label}-fw"
  tags            = ["prod", "gateway", "platform"]
  inbound_policy  = "DROP"
  outbound_policy = "ACCEPT"
}
