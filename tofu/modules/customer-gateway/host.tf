# The host: Linode, its firewall and its tailnet join key. Ansible
# (ansible/roles/openclaw-gateway) configures the inside over the tailnet.

# Single use, pre-approved, one hour. It is in the encrypted state and in the
# instance's Metadata user data; after first boot it is spent. It replaces
# the browser login step of the hand build.
resource "tailscale_tailnet_key" "join" {
  reusable            = false
  ephemeral           = false
  preauthorized       = true
  expiry              = 3600
  tags                = ["tag:customer"]
  description         = "${local.host} first boot"
  recreate_if_invalid = "never"
}

# Facts that are not in the name (platform#514). The region stays the
# instance's own region field, so the name stays short.
locals {
  tags = ["customer", "env:prod", "role:gw", "client:${var.client_id}"]
}

# Inbound: drop everything. cloudflared and Tailscale both dial out.
resource "linode_firewall" "gateway" {
  label           = "${local.host}-fw"
  tags            = local.tags
  inbound_policy  = "DROP"
  outbound_policy = "ACCEPT"
  # Attached through linode_instance.gateway.firewall_id, at create time.
}

resource "linode_instance" "gateway" {
  label  = local.host
  region = var.region
  type   = var.instance_type
  image  = var.image
  tags   = local.tags

  # The gateway's customers-deploy key only (gateway-runner role, deploy
  # keys), so only the gateway's root runs Ansible here. Root login is off
  # (cloud-init), so the key is for the arcforge user. root_pass is not set:
  # Linode makes a random one that is never stored. The break-glass path is the Linode console (Lish) with a
  # password reset.
  authorized_keys = [trimspace(var.gateway_ssh_public_key)]

  backups_enabled = true

  # In place before first boot: the host is never reachable from the internet.
  firewall_id = linode_firewall.gateway.id

  metadata {
    user_data = base64encode(templatefile("${path.module}/cloud-init.yaml.tftpl", {
      hostname               = local.host
      gateway_ssh_public_key = trimspace(var.gateway_ssh_public_key)
      tailscale_version      = var.tailscale_version
      # Package signing keys, checked with gpg --show-keys before each repo
      # is trusted. Re-read on 2026-10-26 from pkgs.tailscale.com (ubuntu/resolute)
      # and pkg.cloudflare.com (cloudflare-public-v2.gpg).
      tailscale_apt_key_fpr  = "2596A99EAAB33821893C0A79458CA832957F5868" # gitleaks:allow (public key fingerprint)
      cloudflare_apt_key_fpr = "CC94B39C77AE7342A68B89628A682D308D4E5E73" # gitleaks:allow (public key fingerprint)
      authkey                = tailscale_tailnet_key.join.key
    }))
  }

  lifecycle {
    # The join key is spent after first boot. A new key must never replace
    # the host and its OpenClaw state.
    ignore_changes = [metadata]
  }
}
