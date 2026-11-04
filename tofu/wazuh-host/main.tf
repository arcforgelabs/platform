# wazuh-1: the Wazuh manager, indexer and dashboard, alone on its own Vultr
# box (platform#185). It holds the security evidence, so it is not in the
# Linode account: a Linode takeover (root reset, rescue, rebuild) cannot wipe
# it. Tailnet only: the Vultr firewall group has no rule, and the host joins
# the tailnet at first boot. Tailscale SSH is off (security#11). Wazuh starts
# without OpenBao and without Keycloak: its boot secrets are made on the host.

# Change this to rebuild wazuh-1 from scratch: the join key's description
# changes, so one apply replaces the key, and with it the server.
# Before a rebuild, delete the old wazuh-1 device record in the Tailscale
# console: else the new box joins as wazuh-1-1 and first boot stops. The
# new box has new SSH host keys: platform-wazuh drops the old ones itself
# when the tailnet device named wazuh-1 is a new one.
# 2026-10-27b: the rebuild after the failed first boot (platform#185).
# 2026-10-27c: again, after 27b joined as wazuh-1-1 (Deploy #399).
# 2026-10-28a: again, after 27c's manager refused api.yaml (Deploy #399).
locals {
  build = "2026-10-28a"
}

# A one-off key to join the tailnet, tagged tag:wazuh. Single use,
# pre-approved, one hour. It is in the encrypted state and in the instance's
# user data; after first boot it is spent.
resource "tailscale_tailnet_key" "join" {
  reusable            = false
  ephemeral           = false
  preauthorized       = true
  expiry              = 3600
  tags                = ["tag:wazuh"]
  description         = "${var.label} first boot ${local.build}"
  recreate_if_invalid = "never"
}

# No rule: Vultr drops all inbound traffic that no rule accepts.
resource "vultr_firewall_group" "wazuh" {
  description = "${var.label}: no inbound"
}

resource "vultr_instance" "wazuh" {
  label             = var.label
  hostname          = var.label
  region            = var.region
  plan              = var.plan
  os_id             = var.os_id
  firewall_group_id = vultr_firewall_group.wazuh.id
  tags              = ["prod", "wazuh", "platform"]
  enable_ipv6       = false
  activation_email  = false
  ddos_protection   = false

  # Daily disk backups at Vultr. Old evidence is also in the R2 archive
  # (tofu/bootstrap, lock rule 365 days).
  backups = "enabled"
  backups_schedule {
    type = "daily"
    hour = 18 # 04:30 to 05:30 Sydney time
  }

  user_data = templatefile("${path.module}/cloud-init.yaml.tftpl", {
    hostname               = var.label
    fqdn                   = "${var.label}.${var.tailnet_domain}"
    tailscale_version      = var.tailscale_version
    tailscale_apt_key_fpr  = "2596A99EAAB33821893C0A79458CA832957F5868" # gitleaks:allow (public key fingerprint)
    authkey                = tailscale_tailnet_key.join.key
    gateway_ssh_public_key = var.gateway_ssh_public_key
    wazuh_version          = var.wazuh_version
    wazuh_install_sha256   = var.wazuh_install_sha256
    finish                 = file("${path.module}/wazuh-finish.sh")
  })

  lifecycle {
    # The join key is spent after first boot, and a changed user data never
    # replaces the host and its evidence. Only a new key (local.build) does.
    ignore_changes       = [user_data]
    replace_triggered_by = [tailscale_tailnet_key.join]
    # false for the one rebuild after the failed first boot of 27 Oct 2026
    # (no evidence on the host yet; platform#185). Set back to true in the
    # pull request that records the rebuild.
    prevent_destroy = false
  }
}
