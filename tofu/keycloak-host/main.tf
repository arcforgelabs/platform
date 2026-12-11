# keycloak-host: the box that runs the Arc Forge sign-in (Keycloak, self-hosted). One job on one Linode in
# Sydney: Keycloak and its own PostgreSQL, nothing else.
#
#   person -> accounts.arcforge.au (Cloudflare, proxied)
#          -> Cloudflare Tunnel: only /realms/ and /resources/ reach the box
#          -> Keycloak on localhost:8080 -> PostgreSQL on the box
#   operator, gateway -> tailnet -> https://prod-keycloak.<tailnet>.ts.net
#          (tailscale serve) -> Keycloak admin console and admin API
#
# The firewall drops every inbound packet: cloudflared and Tailscale both
# dial out. Ansible (ansible/roles/keycloak) configures the inside over the
# tailnet; tofu/keycloak configures the realm through the admin API.

locals {
  production_peers = var.production_peer_enabled && var.label == "prod-keycloak" ? toset(["prod-keycloak-2"]) : toset([])
  first_boot = {
    gateway_ssh_public_key = trimspace(var.gateway_ssh_public_key)
    tailscale_version      = var.tailscale_version
    # Use the same apt signing keys on both Sydney hosts.
    tailscale_apt_key_fpr  = "2596A99EAAB33821893C0A79458CA832957F5868" # gitleaks:allow (public key fingerprint)
    cloudflare_apt_key_fpr = "CC94B39C77AE7342A68B89628A682D308D4E5E73" # gitleaks:allow (public key fingerprint)
  }
}

# Single use, pre-approved, one hour. It is in the encrypted state and in the
# instance's Metadata user data; after first boot it is spent.
resource "tailscale_tailnet_key" "join" {
  reusable            = false
  ephemeral           = false
  preauthorized       = true
  expiry              = 3600
  tags                = ["tag:keycloak"]
  description         = "${var.label} first boot"
  recreate_if_invalid = "never"
}

resource "linode_firewall" "keycloak" {
  label           = "${var.label}-fw"
  tags            = ["prod", "keycloak", "platform"]
  inbound_policy  = "DROP"
  outbound_policy = "ACCEPT"
  # Attached through linode_instance.keycloak.firewall_id, at create time.
}

resource "linode_instance" "keycloak" {
  label  = var.label
  region = var.region
  type   = var.instance_type
  image  = var.image
  tags   = ["prod", "keycloak", "platform"]

  # The operator key only, for the arcforge user; root login is off. Linode
  # makes a random root password that is never stored. The break-glass path
  # is the Linode console (Lish) with a password reset.
  authorized_keys = [trimspace(var.gateway_ssh_public_key)]

  # The nightly database dump to R2 is the backup (ansible/roles/keycloak), and it
  # counts only once a restore drill has proved it.
  backups_enabled = false

  # In place before first boot: the host is never reachable from the internet.
  firewall_id = linode_firewall.keycloak.id

  metadata {
    user_data = base64encode(templatefile("${path.module}/cloud-init.yaml.tftpl", merge(local.first_boot, {
      hostname = var.label
      authkey  = tailscale_tailnet_key.join.key
    })))
  }

  lifecycle {
    # The join key is spent after first boot. A new key must never replace
    # the host and its database.
    ignore_changes = [metadata]
  }
}

resource "tailscale_tailnet_key" "peer" {
  for_each = local.production_peers

  reusable            = false
  ephemeral           = false
  preauthorized       = true
  expiry              = 3600
  tags                = ["tag:keycloak"]
  description         = "${each.key} first boot"
  recreate_if_invalid = "never"
}

resource "linode_instance" "peer" {
  for_each = local.production_peers

  label           = each.key
  region          = var.region
  type            = var.instance_type
  image           = var.image
  tags            = ["prod", "keycloak", "platform"]
  authorized_keys = [trimspace(var.gateway_ssh_public_key)]
  backups_enabled = false
  firewall_id     = linode_firewall.keycloak.id

  # First boot installs the connector without starting it or sending traffic here.
  metadata {
    user_data = base64encode(templatefile("${path.module}/cloud-init.yaml.tftpl", merge(local.first_boot, {
      hostname = each.key
      authkey  = tailscale_tailnet_key.peer[each.key].key
    })))
  }

  lifecycle {
    ignore_changes = [metadata]
  }
}
