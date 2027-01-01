# #2755. Reserve one isolated first host. The Staff request and owner
# stay in the database. No customer service or support route is published.
locals {
  staff_stage     = terraform.workspace == "box-brtnrg" ? { brtnrg = "prod-gw-brtnrg-01" } : {}
  staff_stage_ssh = "brtnrg-01-build.${var.zone_name}"
}

resource "random_bytes" "staff_stage" {
  for_each = local.staff_stage
  length   = 32

  lifecycle {
    precondition {
      condition = (
        var.runner_canary_access == null && length(local.state_boxes) == 0 &&
        length(local.pilot) == 0 && !contains(keys(local.customers), each.key) &&
        alltrue([for k, c in local.customers :
          !contains(keys(local.inventory[k]), each.key) &&
          !contains(keys(try(c.removed, {})), each.key)
        ]) &&
        try(length(local.build_token_id) > 0, false) &&
        length(trimspace(var.gateway_ssh_public_key)) > 0
      )
      error_message = "Staging needs an unused slot, shared build identity and gateway key."
    }
  }
}

resource "cloudflare_zero_trust_tunnel_cloudflared" "staff_stage" {
  for_each      = local.staff_stage
  account_id    = var.account_id
  name          = "${each.key}-01-build"
  config_src    = "cloudflare"
  tunnel_secret = random_bytes.staff_stage[each.key].base64
}

resource "cloudflare_zero_trust_access_policy" "staff_stage" {
  for_each         = local.staff_stage
  account_id       = var.account_id
  name             = "${each.key} 01 build only"
  decision         = "non_identity"
  session_duration = "1h"
  include          = [{ service_token = { token_id = local.build_token_id } }]
  depends_on       = [random_bytes.staff_stage]
}

resource "cloudflare_zero_trust_access_application" "staff_stage" {
  for_each             = local.staff_stage
  account_id           = var.account_id
  type                 = "self_hosted"
  name                 = "${each.key} 01 build only"
  domain               = local.staff_stage_ssh
  destinations         = [{ type = "public", uri = local.staff_stage_ssh }]
  app_launcher_visible = false
  session_duration     = "1h"
  policies             = [{ id = cloudflare_zero_trust_access_policy.staff_stage[each.key].id, precedence = 1 }]
}

resource "cloudflare_zero_trust_tunnel_cloudflared_config" "staff_stage" {
  for_each   = local.staff_stage
  account_id = var.account_id
  tunnel_id  = cloudflare_zero_trust_tunnel_cloudflared.staff_stage[each.key].id
  config = {
    ingress = concat(
      [{ hostname = local.staff_stage_ssh, service = "ssh://localhost:2222" }],
      [for app in data.cloudflare_zero_trust_access_application.stage_browser : {
        hostname = app.domain
        service  = "unix:/run/stage-2835-web.sock"
        origin_request = {
          access = {
            required  = true
            team_name = var.team_name
            aud_tag   = [app.aud]
          }
        }
      }],
      [for app in cloudflare_zero_trust_access_application.stage_operator : {
        hostname = app.domain
        service  = "ssh://127.0.0.1:2223"
        origin_request = {
          access = {
            required  = true
            team_name = var.team_name
            aud_tag   = [app.aud]
          }
        }
      }],
      [{ service = "http_status:404" }]
    )
  }
  depends_on = [cloudflare_zero_trust_access_application.staff_stage]
}

resource "cloudflare_dns_record" "staff_stage" {
  for_each   = local.staff_stage
  zone_id    = data.cloudflare_zone.space.zone_id
  name       = local.staff_stage_ssh
  type       = "CNAME"
  content    = "${cloudflare_zero_trust_tunnel_cloudflared.staff_stage[each.key].id}.cfargotunnel.com"
  proxied    = true
  ttl        = 1
  depends_on = [cloudflare_zero_trust_tunnel_cloudflared_config.staff_stage]
}

resource "vultr_firewall_group" "staff_stage" {
  count       = length(local.staff_stage)
  description = "prod-gw-brtnrg-01: build tunnel only (tofu/customers)"
  depends_on  = [random_bytes.staff_stage]
}

# An empty group does not filter packets. Permit only ICMP from a
# documentation address so filtering starts before the server boots.
resource "vultr_firewall_rule" "staff_stage" {
  count             = length(local.staff_stage)
  firewall_group_id = vultr_firewall_group.staff_stage[0].id
  protocol          = "icmp"
  ip_type           = "v4"
  subnet            = "192.0.2.1"
  subnet_size       = 32
}

resource "vultr_instance" "staff_stage" {
  for_each          = local.staff_stage
  label             = each.value
  hostname          = each.value
  region            = "syd"
  plan              = "vx1-g-2c-8g-120s"
  os_id             = 2760
  firewall_group_id = vultr_firewall_group.staff_stage[0].id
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
      t = cloudflare_zero_trust_tunnel_cloudflared.staff_stage[each.key].id
      s = random_bytes.staff_stage[each.key].base64
    }))
    metadata_guard      = trimspace(file("${path.module}/../modules/gateway-host/metadata-guard.nft"))
    metadata_guard_unit = trimspace(file("${path.module}/../modules/gateway-host/arcforge-metadata-guard.service"))
  })
  depends_on = [cloudflare_dns_record.staff_stage, vultr_firewall_rule.staff_stage]
  lifecycle {
    ignore_changes  = [user_data, os_id]
    prevent_destroy = true
  }
}

resource "vultr_block_storage" "staff_stage" {
  for_each             = local.staff_stage
  label                = "${each.value}-worktrees"
  region               = "syd"
  size_gb              = 40
  block_type           = "high_perf"
  attached_to_instance = vultr_instance.staff_stage[each.key].id
  live                 = true
  lifecycle {
    prevent_destroy = true
  }
}

# Only pass the reviewed inventory from the caller. Never create a second
# browser application or change the non-identity build policy.
variable "stage_browser" {
  type = object({
    hostname = string
    app_id   = string
    oidc_id  = string
    audience = string
  })
  default = null
  validation {
    condition = var.stage_browser == null ? true : (
      var.stage_browser.hostname == "brtnrg.arcforge.space" &&
      can(regex("^[a-f0-9]{64}$", var.stage_browser.audience)) &&
      alltrue([for id in [var.stage_browser.app_id, var.stage_browser.oidc_id] :
      can(regex("^[a-f0-9]{8}(-[a-f0-9]{4}){3}-[a-f0-9]{12}$", id))])
    )
    error_message = "A reviewed browser identity and exact audience are required."
  }
}

data "cloudflare_zero_trust_access_application" "stage_browser" {
  for_each   = var.stage_browser == null ? {} : local.staff_stage
  account_id = var.account_id
  app_id     = var.stage_browser.app_id
  lifecycle {
    postcondition {
      condition = (
        var.zone_name == "arcforge.space" && self.domain == "${each.key}.${var.zone_name}" &&
        self.type == "self_hosted" && self.domain == var.stage_browser.hostname &&
        var.stage_browser.oidc_id == local.idp_by_login.arcforge &&
        self.aud == var.stage_browser.audience && var.team_name == "arcforgelabs" &&
        try(one(self.allowed_idps) == var.stage_browser.oidc_id, false)
      )
      error_message = "Browser Access application or provider differs from inventory."
    }
  }
}
