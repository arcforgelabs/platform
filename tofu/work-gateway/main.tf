# The successor to Haven (prod-arc-haven): Arc Forge's own OpenClaw Gateway
# on one Vultr bare metal server (platform#792). The old Linode Haven is not
# imported or changed here; it is deleted later with its own named go.
# Related: arcforgelabs/platform#176, #127, #791.

# Haven's tailnet tag: the grants to OpenBao (tcp:8200), Crabbox lease SSH and
# the gateway's OpenSSH (tcp:2222) already use it (tofu/tailscale/policy.hujson).
resource "tailscale_tailnet_key" "join" {
  reusable            = false
  ephemeral           = false
  preauthorized       = true
  expiry              = 3600
  tags                = [var.tailnet_tag]
  description         = "${var.label} first boot"
  recreate_if_invalid = "never"
}

# Vultr firewall groups do not attach to bare metal. The host firewall
# (nftables in first boot, policy drop) is the only inbound guard. Accepted
# edge case: the public address is open from first power-on until cloud-init
# loads nftables (seconds, before any service but stock sshd on port 22 with
# key-only sign-in is up).
resource "vultr_bare_metal_server" "work" {
  label            = var.label
  hostname         = var.label
  region           = var.region
  plan             = var.plan
  os_id            = var.os_id
  tags             = ["prod", "work-gateway", "platform"]
  enable_ipv6      = false
  activation_email = false

  user_data = templatefile("${path.module}/cloud-init.yaml.tftpl", {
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
    ignore_changes  = [user_data]
    prevent_destroy = true
  }
}
