# Team Gateway: initially RoboForge alone, deployed by Aegis through
# prod-forge-gateway on approved Vultr bare metal (platform#846).
# Haven migration and deletion are separate later stages; no change here.
# Related: arcforgelabs/platform#176, #127, #791.

# Haven's tailnet tag: the grants to OpenBao (tcp:8200), Crabbox lease SSH and
# the gateway's OpenSSH (tcp:2222) already use it (tofu/tailscale/policy.hujson).
# Four hours: bare metal runs hardware checks, an OS install and a RAID 1
# build before cloud-init. Vultr publishes no build time; record it in the
# Deploy record. The key is single-use and removed on first boot.
resource "tailscale_tailnet_key" "join" {
  reusable            = false
  ephemeral           = false
  preauthorized       = true
  expiry              = 14400
  tags                = [var.tailnet_tag]
  description         = "${var.label} first boot"
  recreate_if_invalid = "never"
}

# The Vultr provider cannot attach a firewall group to bare metal (no
# firewall_group_id in 2.33.2 or on master). The host firewall
# (nftables in first boot, policy drop) is the only inbound guard. Accepted
# edge case: the public address is open from first power-on until cloud-init
# loads nftables (seconds, before any service but stock sshd on port 22 with
# key-only sign-in is up).
# mdisk_mode mirrors the two NVMe disks (RAID 1). The provider default is "none":
# one disk fault would then lose Arc's state (README, Run and maintain).
resource "vultr_bare_metal_server" "work" {
  label            = var.label
  hostname         = var.label
  region           = var.region
  plan             = var.plan
  os_id            = var.os_id
  tags             = ["prod", "work-gateway", "platform"]
  enable_ipv6      = false
  activation_email = false
  mdisk_mode       = "raid1"

  user_data = templatefile("${path.module}/cloud-init.yaml.tftpl", {
    layout_collector       = file("${path.module}/collect-layout.py")
    layout_sha256          = filesha256("${path.module}/collect-layout.py")
    hostname               = var.label
    fqdn                   = "${var.label}.${var.tailnet_domain}"
    tailscale_version      = var.tailscale_version
    tailnet_tag            = var.tailnet_tag
    tailscale_apt_key_fpr  = "2596A99EAAB33821893C0A79458CA832957F5868" # gitleaks:allow (public key fingerprint)
    cloudflare_apt_key_fpr = "CC94B39C77AE7342A68B89628A682D308D4E5E73" # gitleaks:allow (public key fingerprint)
    authkey                = tailscale_tailnet_key.join.key
    gateway_ssh_public_key = var.gateway_ssh_public_key
  })

  lifecycle {
    # A spent join key or a template edit must not replace a running server.
    # On bare metal an os_id change is an in-place PATCH that wipes the disks
    # (provider 2.33.2 Update; Vultr "change OS"), which prevent_destroy does
    # not block. A new OS is a new server and a state move.
    ignore_changes  = [user_data, os_id]
    prevent_destroy = true
  }
}
