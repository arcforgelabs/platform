# prod-staff-keycloak: the staff Keycloak, alone on its own Vultr box
# (platform#182). It guards every Linode, so it is not in the Linode account.
# Tailnet only: the Vultr firewall group has no rule, so it drops every
# inbound packet from the internet, and the host joins the tailnet at first
# boot. Tailscale SSH is off (security#11). The host configures itself at
# first boot; the realm is OpenTofu code in tofu/staff-keycloak.

# A one-off key to join the tailnet, tagged tag:staff-keycloak. Single use,
# pre-approved, one hour. It is in the encrypted state and in the instance's
# user data; after first boot it is spent.
resource "tailscale_tailnet_key" "join" {
  reusable            = false
  ephemeral           = false
  preauthorized       = true
  expiry              = 3600
  tags                = ["tag:staff-keycloak"]
  description         = "${var.label} first boot"
  recreate_if_invalid = "never"
}

# No rule: Vultr drops all inbound traffic that no rule accepts. Tailscale
# needs no inbound port; it connects out and traverses NAT.
resource "vultr_firewall_group" "keycloak" {
  description = "${var.label}: no inbound"
}

resource "vultr_instance" "keycloak" {
  label             = var.label
  hostname          = var.label
  region            = var.region
  plan              = var.plan
  os_id             = var.os_id
  firewall_group_id = vultr_firewall_group.keycloak.id
  tags              = ["prod", "staff-keycloak", "platform"]
  enable_ipv6       = false
  activation_email  = false
  ddos_protection   = false

  # Daily disk backups at Vultr, which hold the nightly pg_dump as well. The
  # registered YubiKeys are only in this database.
  backups = "enabled"
  backups_schedule {
    type = "daily"
    hour = 17 # 03:30 to 04:30 Sydney time
  }

  user_data = templatefile("${path.module}/cloud-init.yaml.tftpl", {
    hostname               = var.label
    fqdn                   = "${var.label}.${var.tailnet_domain}"
    tailscale_version      = var.tailscale_version
    tailscale_apt_key_fpr  = "2596A99EAAB33821893C0A79458CA832957F5868" # gitleaks:allow (public key fingerprint)
    authkey                = tailscale_tailnet_key.join.key
    keycloak_image         = var.keycloak_image
    gateway_ssh_public_key = var.gateway_ssh_public_key
    # UTC, as OpenSSH expiry-time reads it. Fixed at create (user_data is ignored after).
    gateway_ssh_expiry = formatdate("YYYYMMDDhhmm", timeadd(plantimestamp(), "${var.gateway_ssh_window_hours}h"))
    yubico_roots       = trimspace(file("${path.module}/yubico-fido-roots.pem"))
  })

  lifecycle {
    # The join key is spent after first boot. A new key must never replace
    # the host and its database.
    ignore_changes  = [user_data]
    prevent_destroy = true
  }
}
