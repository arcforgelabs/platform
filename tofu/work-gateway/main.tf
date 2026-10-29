# Scaffold only. The live hand build is not imported or changed.
# Related: arcforgelabs/platform#176, arcforgelabs/platform#215.

# The current host uses tag:customer. A dedicated tag waits for
# arcforgelabs/platform#452 and a separate policy change.
resource "tailscale_tailnet_key" "join" {
  reusable            = false
  ephemeral           = false
  preauthorized       = true
  expiry              = 3600
  tags                = ["tag:customer"]
  description         = "${var.label} first boot"
  recreate_if_invalid = "never"
}

# No rules: Vultr drops all inbound traffic. Tailscale can join outbound.
resource "vultr_firewall_group" "work" {
  description = "${var.label}: no inbound"
}

resource "vultr_instance" "work" {
  label             = var.label
  hostname          = var.label
  region            = var.region
  plan              = var.plan
  os_id             = var.os_id
  firewall_group_id = vultr_firewall_group.work.id
  tags              = ["prod", "work-gateway", "platform"]
  enable_ipv6       = false
  activation_email  = false
  ddos_protection   = false
  backups           = "disabled"

  user_data = templatefile("${path.module}/cloud-init.yaml.tftpl", {
    hostname               = var.label
    fqdn                   = "${var.label}.${var.tailnet_domain}"
    tailscale_version      = var.tailscale_version
    tailscale_apt_key_fpr  = "2596A99EAAB33821893C0A79458CA832957F5868" # gitleaks:allow (public key fingerprint)
    cloudflare_apt_key_fpr = "CC94B39C77AE7342A68B89628A682D308D4E5E73" # gitleaks:allow (public key fingerprint)
    authkey                = tailscale_tailnet_key.join.key
    gateway_ssh_public_key = var.gateway_ssh_public_key
  })

  lifecycle {
    # A spent join key or a template edit must not replace a running host.
    ignore_changes  = [user_data]
    prevent_destroy = true
  }
}
