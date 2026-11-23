# chatwoot-1: Chatwoot Community edition, the Arc Forge support desk (Citadel
# step 5, Samuel 23 Nov 2026: "Chatwoot on our own box, Community edition",
# then "Yes, build it" at about US$24 a month). It holds support tickets,
# so it is alone on its own Vultr box with daily backups.
#
#   staff browser -> support.arcforge.au -> Cloudflare Access (Arc Forge
#   sign-in, members of the Arc Forge account only) -> tunnel ->
#   cloudflared on the box (checks the Access token again) -> Chatwoot on
#   127.0.0.1:3000
#
# No inbound port: the Vultr firewall group has no rule and the host
# firewall drops all new inbound traffic except SSH from the tailnet. The
# tunnel connects out. Only the gateway reaches SSH, over the tailnet
# (tag:chatwoot). Tailscale SSH is off (security#11). Chatwoot's boot
# secrets are made on the host and never leave it.

# Change this to rebuild chatwoot-1 from scratch: the join key's description
# changes, so one apply replaces the key, and with it the server. First set
# prevent_destroy to false in a pull request, with its reason, and delete
# the old chatwoot-1 device in the Tailscale console: else the new box joins
# as chatwoot-1-1 and first boot stops.
locals {
  build = "2026-11-23a"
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
    compose = templatefile("${path.module}/docker-compose.yaml.tftpl", {
      chatwoot_image = var.chatwoot_image
      postgres_image = var.postgres_image
      redis_image    = var.redis_image
    })
  }
}

# A one-off key to join the tailnet, tagged tag:chatwoot. Single use,
# pre-approved, one hour. It is in the encrypted state and in the instance's
# user data; after first boot it is spent.
resource "tailscale_tailnet_key" "join" {
  reusable            = false
  ephemeral           = false
  preauthorized       = true
  expiry              = 3600
  tags                = ["tag:chatwoot"]
  description         = "${var.label} first boot ${local.build}"
  recreate_if_invalid = "never"
}

# No rule: Vultr drops all inbound traffic that no rule accepts.
resource "vultr_firewall_group" "chatwoot" {
  description = "${var.label}: no inbound"
}

resource "vultr_instance" "chatwoot" {
  label             = var.label
  hostname          = var.label
  region            = var.region
  plan              = var.plan
  os_id             = var.os_id
  firewall_group_id = vultr_firewall_group.chatwoot.id
  tags              = ["prod", "chatwoot", "platform"]
  enable_ipv6       = false
  activation_email  = false
  ddos_protection   = false

  # Daily disk backups at Vultr: the tickets, contacts and attachments are
  # only on this disk.
  backups = "enabled"
  backups_schedule {
    type = "daily"
    hour = 17 # 03:30 to 04:30 Adelaide time
  }

  # The two secrets join the rest only here: the join key and the token.
  user_data = templatefile("${path.module}/cloud-init.yaml.tftpl", merge(local.first_boot, {
    authkey      = tailscale_tailnet_key.join.key
    tunnel_token = data.cloudflare_zero_trust_tunnel_cloudflared_token.chatwoot.token
  }))

  lifecycle {
    # The join key is spent after first boot, and a changed user data never
    # replaces the host and its tickets. Only a new key (local.build) does.
    ignore_changes       = [user_data]
    replace_triggered_by = [tailscale_tailnet_key.join]
    # chatwoot-1 holds support tickets. A rebuild needs a pull request that
    # sets this to false, with its reason.
    prevent_destroy = true
  }
}
