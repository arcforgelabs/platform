# Change this to rebuild sure-1 from scratch: the join key's description
# changes, so one apply replaces the key, and with it the server. First set
# prevent_destroy to false in a pull request, with its reason, and delete
# the old sure-1 device in the Tailscale console: else the new box joins
# as sure-1-1 and first boot stops.
locals {
  build = "2026-12-12a"
}

# Everything first boot needs except the two secrets (tests read it too).
locals {
  first_boot = {
    hostname               = var.label
    fqdn                   = "${var.label}.${var.tailnet_domain}"
    public_url             = "https://${var.hostname}"
    tailscale_version      = var.tailscale_version
    tailscale_apt_key_fpr  = "2596A99EAAB33821893C0A79458CA832957F5868" # gitleaks:allow (public key fingerprint)
    cloudflare_apt_key_fpr = "CC94B39C77AE7342A68B89628A682D308D4E5E73" # gitleaks:allow (public key fingerprint)
    gateway_ssh_public_key = var.gateway_ssh_public_key
    owner_email            = var.sure_owner_email
    bind_owner             = file("${path.module}/bind-owner.rb")
    compose = templatefile("${path.module}/docker-compose.yaml.tftpl", {
      sure_image     = var.sure_image
      postgres_image = var.postgres_image
      redis_image    = var.redis_image
    })
  }
}

# A one-off key to join the tailnet, tagged tag:sure. Single use,
# pre-approved, one hour. It is in the encrypted state and in the instance's
# user data; after first boot it is spent.
resource "tailscale_tailnet_key" "join" {
  reusable            = false
  ephemeral           = false
  preauthorized       = true
  expiry              = 3600
  tags                = ["tag:sure"]
  description         = "${var.label} first boot ${local.build}"
  recreate_if_invalid = "never"
}

# No rule: Vultr drops all inbound traffic that no rule accepts.
resource "vultr_firewall_group" "sure" {
  description = "${var.label}: no inbound"
}

resource "vultr_instance" "sure" {
  label             = var.label
  hostname          = var.label
  region            = var.region
  plan              = var.plan
  os_id             = var.os_id
  firewall_group_id = vultr_firewall_group.sure.id
  tags              = ["prod", "sure", "platform"]
  enable_ipv6       = false
  activation_email  = false
  ddos_protection   = false

  backups = "disabled"

  # The two secrets join the rest only here: the join key and the token.
  user_data = templatefile("${path.module}/cloud-init.yaml.tftpl", merge(local.first_boot, {
    authkey      = tailscale_tailnet_key.join.key
    tunnel_token = data.cloudflare_zero_trust_tunnel_cloudflared_token.sure.token
  }))

  lifecycle {
    # The join key is spent after first boot, and a changed user data never
    # replaces the host and its tickets. Only a new key (local.build) does.
    ignore_changes       = [user_data]
    replace_triggered_by = [tailscale_tailnet_key.join]
    # Protect the financial database from accidental instance removal.
    prevent_destroy = true
  }
}
