locals {
  name           = "keycloak-ha-rehearsal"
  hostname       = "${local.name}.arcforge.au"
  account_id     = "fdc03af65091401927c0557d895df743"
  nodes          = var.keycloak_rehearsal == null ? toset([]) : toset(["a", "b"])
  active         = length(local.nodes) > 0 ? 1 : 0
  lease_tag      = var.keycloak_rehearsal == null ? null : "${local.name}-${var.keycloak_rehearsal.run_id}"
  firewall_label = var.keycloak_rehearsal == null ? null : "kc-ha-${var.keycloak_rehearsal.run_id}"
}

data "cloudflare_zone" "rehearsal" {
  count = local.active
  filter = {
    name = "arcforge.au"
  }
}

resource "linode_firewall" "rehearsal" {
  count           = local.active
  label           = local.firewall_label
  tags            = ["platform", "rehearsal", local.lease_tag]
  inbound_policy  = "DROP"
  outbound_policy = "ACCEPT"

  inbound {
    label    = "gateway-ssh"
    action   = "ACCEPT"
    protocol = "TCP"
    ports    = "22"
    ipv4     = ["${var.keycloak_rehearsal.gateway_ipv4}/32"]
  }
}

# Each host gets a different SSH identity. The gateway pins its public key
# before submitting any database or tunnel credential. The private half is
# ephemeral and lives in encrypted stack state and the matching Linode only.
resource "tls_private_key" "host" {
  for_each  = local.nodes
  algorithm = "ED25519"
}

resource "linode_instance" "node" {
  for_each         = local.nodes
  label            = "${local.name}-${each.key}"
  region           = "ap-southeast"
  type             = "g6-standard-2"
  image            = "linode/ubuntu26.04"
  tags             = ["platform", "rehearsal", local.lease_tag]
  backups_enabled  = false
  watchdog_enabled = false
  firewall_id      = linode_firewall.rehearsal[0].id
  authorized_keys  = [var.keycloak_rehearsal.gateway_ssh_public_key]

  metadata {
    user_data = base64encode("#cloud-config\n${yamlencode({
      hostname     = "${local.name}-${each.key}"
      disable_root = true
      ssh_pwauth   = false
      ssh_keys = {
        ed25519_private = tls_private_key.host[each.key].private_key_openssh
        ed25519_public  = trimspace(tls_private_key.host[each.key].public_key_openssh)
      }
      users = [{
        name                = "rehearsal"
        shell               = "/bin/bash"
        lock_passwd         = true
        sudo                = "ALL=(ALL) NOPASSWD:ALL"
        ssh_authorized_keys = [var.keycloak_rehearsal.gateway_ssh_public_key]
      }]
    })}")
  }

  lifecycle {
    precondition {
      condition = (
        timecmp(var.keycloak_rehearsal.expires_at, plantimestamp()) > 0 &&
        timecmp(var.keycloak_rehearsal.expires_at, timeadd(plantimestamp(), "2h")) <= 0
      )
      error_message = "Open the rehearsal for at most two hours. Reconcile and delete any existing hosts when it expires."
    }
  }
}

resource "random_bytes" "tunnel" {
  count  = local.active
  length = 32
}

resource "cloudflare_zero_trust_tunnel_cloudflared" "rehearsal" {
  count         = local.active
  account_id    = local.account_id
  name          = local.lease_tag
  config_src    = "cloudflare"
  tunnel_secret = random_bytes.tunnel[0].base64
}

resource "cloudflare_zero_trust_tunnel_cloudflared_config" "rehearsal" {
  count      = local.active
  account_id = local.account_id
  tunnel_id  = cloudflare_zero_trust_tunnel_cloudflared.rehearsal[0].id
  config = {
    ingress = concat(
      [for path in ["^/realms/rehearsal/", "^/resources/"] : {
        hostname = local.hostname
        path     = path
        service  = "http://127.0.0.1:8080"
      }],
      [{ service = "http_status:404" }],
    )
  }
}

resource "cloudflare_dns_record" "rehearsal" {
  count   = local.active
  zone_id = data.cloudflare_zone.rehearsal[0].zone_id
  name    = local.hostname
  type    = "CNAME"
  content = "${cloudflare_zero_trust_tunnel_cloudflared.rehearsal[0].id}.cfargotunnel.com"
  proxied = true
  ttl     = 1
  comment = local.lease_tag

  depends_on = [cloudflare_zero_trust_tunnel_cloudflared_config.rehearsal]
}

output "nodes" {
  description = "Only the temporary rehearsal nodes and their pinned SSH host keys."
  value = {
    for name, instance in linode_instance.node : name => {
      linode_id    = instance.id
      ipv4         = one(instance.ipv4)
      ssh_host_key = trimspace(tls_private_key.host[name].public_key_openssh)
    }
  }
}

output "tunnel_token" {
  description = "Read only by the gateway when delivering the dedicated tunnel to these two nodes."
  sensitive   = true
  value = local.active == 0 ? null : base64encode(jsonencode({
    a = local.account_id
    t = cloudflare_zero_trust_tunnel_cloudflared.rehearsal[0].id
    s = random_bytes.tunnel[0].base64
  }))
}

output "issuer" {
  description = "Synthetic realm issuer, distinct from customer and staff sign-in."
  value       = local.active == 0 ? null : "https://${local.hostname}/realms/rehearsal"
}
