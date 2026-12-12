# Every name takes the box ID. The first box of an account keeps the client
# ID, so a version 1 customer file names the same things as before.
locals {
  box_id          = coalesce(var.box_id, var.client_id)
  host            = "prod-gw-${local.box_id}-${var.instance}"
  hostname        = "${local.box_id}.${var.zone_name}"
  widget_hostname = "${local.box_id}-widgets.${var.zone_name}"
  ssh_hostname    = "${local.box_id}-ssh.${var.zone_name}"
  voice_hostname  = var.voice ? "${local.box_id}-voice.${var.zone_name}" : ""
  hooks_hostname  = var.hooks_host || var.hubspot ? "${local.box_id}-hooks.${var.zone_name}" : ""
  # One webhook path for each supplier plugin that is on (gateway-edge hook_routes).
  hook_routes = var.hubspot ? ["hubspot"] : []
}
# The tunnel secret, made here so the token is built in code and a read-only
# plan never reads it from Cloudflare. It is in the encrypted
# state only. Setting it updates a tunnel made before in place (same id,
# new secret), once; that host then needs the new token.
resource "random_bytes" "tunnel_secret" {
  length = 32
}

resource "cloudflare_zero_trust_access_service_token" "runner_canary" {
  count = var.runner_canary_access ? 1 : 0

  account_id = var.account_id
  name       = "Arc Forge runner canary ${local.box_id}"
  duration   = "24h"
}

module "edge" {
  source          = "../gateway-edge"
  name            = local.box_id
  hostname        = local.hostname
  widget_hostname = local.widget_hostname
  ssh_hostname    = local.ssh_hostname
  voice_hostname  = local.voice_hostname
  hooks_hostname  = local.hooks_hostname
  hook_routes     = local.hook_routes
  # The token is built from this secret, never read.
  token_from_secret = true
  tunnel_secret     = random_bytes.tunnel_secret.base64
  # The gateway's build runs reach sshd through the tunnel.
  build_service_token_id = var.runner_canary_access ? cloudflare_zero_trust_access_service_token.runner_canary[0].id : var.build_service_token_id
  # Only the customer's grant opens support access.
  support_until = var.support_until
  # Connect a computer: the OpenClaw desktop app passes Access with the
  # person's WARP sign-in (tofu/keycloak warp.tf).
  allow_warp         = true
  tunnel_name        = "${local.box_id}-gw"
  backup_bucket      = "${local.box_id}-gw-backups"
  dns_comment        = "${local.box_id} OpenClaw, tofu/customers"
  staff_email_domain = var.staff_email_domain
  staff_emails       = var.staff_emails
  # Arc Forge sign-in: the account's members, by the organization claim.
  # The file holds no staff list (customers/README.md, version 2).
  account_claim        = var.login == "arcforge" ? var.client_id : ""
  ssh_group_support    = var.ssh_group_support
  ssh_support_group    = var.ssh_support_group
  support_group_id     = var.support_group_id
  account_id           = var.account_id
  zone_id              = var.zone_id
  team_name            = var.team_name
  identity_provider_id = var.identity_provider_id
}

# Preserve existing state, including both keyed DNS records and the token data.
moved {
  from = cloudflare_zero_trust_access_group.staff
  to   = module.edge.cloudflare_zero_trust_access_group.staff
}
moved {
  from = cloudflare_zero_trust_access_policy.staff
  to   = module.edge.cloudflare_zero_trust_access_policy.staff
}
moved {
  from = cloudflare_zero_trust_access_policy.support
  to   = module.edge.cloudflare_zero_trust_access_policy.support
}
moved {
  from = cloudflare_zero_trust_access_application.gateway
  to   = module.edge.cloudflare_zero_trust_access_application.gateway
}
moved {
  from = cloudflare_zero_trust_tunnel_cloudflared.gateway
  to   = module.edge.cloudflare_zero_trust_tunnel_cloudflared.gateway
}
moved {
  from = cloudflare_zero_trust_tunnel_cloudflared_config.gateway
  to   = module.edge.cloudflare_zero_trust_tunnel_cloudflared_config.gateway
}
moved {
  from = data.cloudflare_zero_trust_tunnel_cloudflared_token.gateway
  to   = module.edge.data.cloudflare_zero_trust_tunnel_cloudflared_token.gateway
}
moved {
  from = cloudflare_dns_record.gateway
  to   = module.edge.cloudflare_dns_record.gateway
}
moved {
  from = cloudflare_r2_bucket.backups
  to   = module.edge.cloudflare_r2_bucket.backups
}
