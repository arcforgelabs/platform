# prod-rustdesk-relay: Samuel's RustDesk ID server and relay, alone on its own
# Nanode (one job per box, Samuel 25 Oct 2026; platform#155). It replaces the
# relay on prod-monitoring with new keys. The relay is public by design: it
# is the remote desktop path when Tailscale or SSH is broken, so clients reach
# it over the internet, not the tailnet.

data "cloudflare_zone" "main" {
  filter = {
    name = var.zone_name
  }
}

# Single use, pre-approved, one hour. It is in the encrypted state and in the
# instance's Metadata user data; after first boot it is spent.
resource "tailscale_tailnet_key" "join" {
  reusable            = false
  ephemeral           = false
  preauthorized       = true
  expiry              = 3600
  tags                = ["tag:rustdesk-relay"]
  description         = "${var.label} first boot"
  recreate_if_invalid = "never"
}

# Inbound: only the RustDesk ports. Admin SSH (2222) is reached over the
# tailnet, which needs no inbound port. 21118 and 21119 (web client) stay
# closed.
resource "linode_firewall" "relay" {
  label           = "${var.label}-fw"
  tags            = ["prod", "rustdesk", "platform"]
  inbound_policy  = "DROP"
  outbound_policy = "ACCEPT"

  inbound {
    label    = "rustdesk-tcp"
    action   = "ACCEPT"
    protocol = "TCP"
    ports    = "21115-21117"
    ipv4     = ["0.0.0.0/0"]
    ipv6     = ["::/0"]
  }

  inbound {
    label    = "rustdesk-udp"
    action   = "ACCEPT"
    protocol = "UDP"
    ports    = "21116"
    ipv4     = ["0.0.0.0/0"]
    ipv6     = ["::/0"]
  }
  # Attached through linode_instance.relay.firewall_id, at create time.
}

resource "linode_instance" "relay" {
  label  = var.label
  region = var.region
  type   = var.instance_type
  image  = var.image
  tags   = ["prod", "rustdesk", "platform"]

  # The operator key only. Root login is off (cloud-init). root_pass is not
  # set: Linode makes a random one that is never stored. The break-glass path
  # is the Linode console (Lish) with a password reset.
  authorized_keys = [trimspace(var.operator_ssh_public_key)]

  # No backups: a rebuild makes new keys, and Samuel pairs his devices again.
  backups_enabled = false

  firewall_id = linode_firewall.relay.id

  metadata {
    user_data = base64encode(templatefile("${path.module}/cloud-init.yaml.tftpl", {
      hostname                = var.label
      public_name             = var.hostname
      operator_ssh_public_key = trimspace(var.operator_ssh_public_key)
      tailscale_version       = var.tailscale_version
      # Read on 2026-10-14 from pkgs.tailscale.com (ubuntu/noble).
      tailscale_apt_key_fpr = "2596A99EAAB33821893C0A79458CA832957F5868" # gitleaks:allow (public key fingerprint)
      authkey               = tailscale_tailnet_key.join.key
      rustdesk_version      = var.rustdesk_server.version
      hbbs_sha256           = var.rustdesk_server.hbbs_sha256
      hbbr_sha256           = var.rustdesk_server.hbbr_sha256
    }))
  }

  lifecycle {
    # The join key is spent after first boot. A new key must never replace
    # the host and its RustDesk keys.
    ignore_changes = [metadata]
  }
}

# DNS only, not proxied: Cloudflare's proxy carries HTTP, not RustDesk.
resource "cloudflare_dns_record" "relay_v4" {
  zone_id = data.cloudflare_zone.main.zone_id
  name    = var.hostname
  type    = "A"
  content = one(linode_instance.relay.ipv4)
  proxied = false
  ttl     = 300
  comment = "RustDesk relay, tofu/prod-rustdesk-relay"
}

resource "cloudflare_dns_record" "relay_v6" {
  zone_id = data.cloudflare_zone.main.zone_id
  name    = var.hostname
  type    = "AAAA"
  content = split("/", linode_instance.relay.ipv6)[0]
  proxied = false
  ttl     = 300
  comment = "RustDesk relay, tofu/prod-rustdesk-relay"
}
