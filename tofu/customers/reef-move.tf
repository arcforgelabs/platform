# #2779. Keep the exact live ingress order and the original Access audience.
# Only the first attended plan keeps 01 while detaching its unverified disk.
variable "reef_detach_only" {
  type    = bool
  default = false
}
locals {
  reef_move     = terraform.workspace == "box-cw42km" ? { cw42km = "prod-gw-cw42km-02" } : {}
  reef_move_ssh = "cw42km-02-build.${var.zone_name}"
}

resource "random_bytes" "reef_move" {
  for_each = local.reef_move
  length   = 32

  lifecycle {
    precondition {
      condition = try(
        local.cloud_boxes[each.key].account == each.key &&
        local.cloud_boxes[each.key].login == "arcforge" &&
        try(local.cloud_boxes[each.key].plan, "vx1-g-2c-8g-120s") == "vx1-g-2c-8g-120s" &&
        local.cloud_boxes[each.key].instance == "02" &&
        local.cloud_boxes[each.key].access == "limited" &&
        local.cloud_boxes[each.key].hubspot &&
        var.runner_canary_access == null && local.build_token_id != "", false
      )
      error_message = "Check the Reef 02 identity, size and access before retiring 01."
    }
  }
}

resource "cloudflare_zero_trust_tunnel_cloudflared" "reef_move" {
  for_each      = local.reef_move
  account_id    = var.account_id
  name          = "${each.key}-02-build"
  config_src    = "cloudflare"
  tunnel_secret = random_bytes.reef_move[each.key].base64
}

resource "cloudflare_zero_trust_access_policy" "reef_move" {
  for_each         = local.reef_move
  account_id       = var.account_id
  name             = "${each.key} 02 build only"
  decision         = "non_identity"
  session_duration = "1h"
  include          = [{ service_token = { token_id = local.build_token_id } }]
  depends_on       = [random_bytes.reef_move]
}

resource "cloudflare_zero_trust_access_application" "reef_move" {
  for_each             = local.reef_move
  account_id           = var.account_id
  type                 = "self_hosted"
  name                 = "${each.key} 02 build only"
  domain               = local.reef_move_ssh
  destinations         = [{ type = "public", uri = local.reef_move_ssh }]
  app_launcher_visible = false
  session_duration     = "1h"
  policies             = [{ id = cloudflare_zero_trust_access_policy.reef_move[each.key].id, precedence = 1 }]
}

resource "cloudflare_zero_trust_tunnel_cloudflared_config" "reef_move" {
  for_each   = local.reef_move
  account_id = var.account_id
  tunnel_id  = cloudflare_zero_trust_tunnel_cloudflared.reef_move[each.key].id
  config = {
    ingress = [
      { hostname = local.reef_move_ssh, service = "ssh://localhost:2222" },
      { hostname = "cw42km-widgets.${var.zone_name}", service = "http://localhost:18790" },
      { hostname = "cw42km-hooks.${var.zone_name}", path = "^/hubspot/webhook$", service = "http://localhost:18789" },
      {
        hostname = "cw42km.${var.zone_name}"
        service  = "http://localhost:18789"
        origin_request = {
          access = {
            required  = true
            team_name = var.team_name
            aud_tag   = [module.team_cloud[each.key].access_aud]
          }
        }
      },
      { service = "http_status:404" }
    ]
  }
  depends_on = [cloudflare_zero_trust_access_application.reef_move]
}

resource "cloudflare_dns_record" "reef_move" {
  for_each   = local.reef_move
  zone_id    = data.cloudflare_zone.space.zone_id
  name       = local.reef_move_ssh
  type       = "CNAME"
  content    = "${cloudflare_zero_trust_tunnel_cloudflared.reef_move[each.key].id}.cfargotunnel.com"
  proxied    = true
  ttl        = 1
  depends_on = [cloudflare_zero_trust_tunnel_cloudflared_config.reef_move]
}

resource "vultr_firewall_group" "reef_move" {
  count       = length(local.reef_move)
  description = "prod-gw-cw42km-02: build tunnel only (tofu/customers)"
  depends_on  = [random_bytes.reef_move]
}

# An empty group does not filter packets. Permit only ICMP from a
# documentation address so filtering starts before the server boots.
resource "vultr_firewall_rule" "reef_move" {
  count             = length(local.reef_move)
  firewall_group_id = vultr_firewall_group.reef_move[0].id
  protocol          = "icmp"
  ip_type           = "v4"
  subnet            = "192.0.2.1"
  subnet_size       = 32
}

resource "vultr_instance" "reef_move" {
  for_each          = local.reef_move
  label             = each.value
  hostname          = each.value
  region            = "syd"
  plan              = "vx1-g-2c-8g-120s"
  os_id             = 2760
  firewall_group_id = vultr_firewall_group.reef_move[0].id
  tags              = ["customer", "env:prod", "role:gw-staging", "client:${each.key}"]
  enable_ipv6       = false
  backups           = "disabled"
  activation_email  = false

  user_data = templatefile("${path.module}/../modules/team-server/cloud-init.yaml.tftpl", {
    hostname               = each.value
    gateway_ssh_public_key = trimspace(var.gateway_ssh_public_key)
    cloudflare_apt_key_fpr = "CC94B39C77AE7342A68B89628A682D308D4E5E73" # gitleaks:allow (public key fingerprint)
    tunnel_token = base64encode(jsonencode({
      a = var.account_id
      t = cloudflare_zero_trust_tunnel_cloudflared.reef_move[each.key].id
      s = random_bytes.reef_move[each.key].base64
    }))
    metadata_guard      = trimspace(file("${path.module}/../modules/gateway-host/metadata-guard.nft"))
    metadata_guard_unit = trimspace(file("${path.module}/../modules/gateway-host/arcforge-metadata-guard.service"))
  })
  depends_on = [cloudflare_dns_record.reef_move, vultr_firewall_rule.reef_move]
  lifecycle {
    ignore_changes  = [user_data, os_id]
    prevent_destroy = true
  }
}

resource "vultr_block_storage" "reef_move" {
  for_each             = local.reef_move
  label                = "${each.value}-worktrees"
  region               = "syd"
  size_gb              = 40
  block_type           = "high_perf"
  attached_to_instance = vultr_instance.reef_move[each.key].id
  live                 = true
  lifecycle {
    prevent_destroy = true
  }
}
