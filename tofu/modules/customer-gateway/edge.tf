# Customer names remain unchanged; the shared edge has no customer ID.
locals {
  host            = "prod-gw-${var.client_id}-${var.instance}"
  hostname        = "${var.client_id}.${var.zone_name}"
  widget_hostname = "${var.client_id}-widgets.${var.zone_name}"
  ssh_hostname    = "${var.client_id}-ssh.${var.zone_name}"
}
# The tunnel secret, made here so the token is built in code and a read-only
# plan never reads it from Cloudflare (platform#633). It is in the encrypted
# state only. Setting it updates a tunnel made before in place (same id,
# new secret), once; that host then needs the new token.
resource "random_bytes" "tunnel_secret" {
  length = 32
}

module "edge" {
  source          = "../gateway-edge"
  name            = var.client_id
  hostname        = local.hostname
  widget_hostname = local.widget_hostname
  ssh_hostname    = local.ssh_hostname
  # The token is built from this secret, never read (platform#633).
  token_from_secret = true
  tunnel_secret     = random_bytes.tunnel_secret.base64
  # The gateway's build runs reach sshd through the tunnel (platform#986).
  build_service_token_id = var.build_service_token_id
  # Only the customer's grant opens support access (platform#986).
  support_until        = var.support_until
  tunnel_name          = "${var.client_id}-gw"
  backup_bucket        = "${var.client_id}-gw-backups"
  dns_comment          = "${var.client_id} OpenClaw, tofu/customers"
  staff_email_domain   = var.staff_email_domain
  staff_emails         = var.staff_emails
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
