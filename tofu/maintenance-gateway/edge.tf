# Staff identity is explicit, never selected from the customer OTP route.
data "cloudflare_zone" "gateway" {
  filter = { name = var.zone_name }
}
data "cloudflare_zero_trust_access_identity_providers" "all" {
  account_id = var.account_id
}
locals {
  staff_identity_provider = one([for p in data.cloudflare_zero_trust_access_identity_providers.all.result : p if p.id == var.staff_identity_provider_id])
}
resource "cloudflare_zero_trust_access_group" "support" {
  account_id = var.account_id
  name       = "aegis Arc Forge support"
  include    = [{ email = { email = var.support_email } }]

  # A blocking precondition, not a warning-only check.
  lifecycle {
    precondition {
      condition     = try(contains(["oidc", "saml"], local.staff_identity_provider.type), false)
      error_message = "Supply the reviewed staff Keycloak Access integration ID (OIDC or SAML), never customer one-time PIN or another provider."
    }
  }
}
module "edge" {
  source               = "../modules/gateway-edge"
  name                 = "aegis"
  hostname             = var.hostname
  widget_hostname      = var.widget_hostname
  tunnel_name          = "aegis-gw"
  backup_bucket        = "arcforge-aegis-backups"
  dns_comment          = "Aegis OpenClaw, tofu/maintenance-gateway"
  staff_emails         = var.staff.emails
  support_group_id     = cloudflare_zero_trust_access_group.support.id
  account_id           = var.account_id
  zone_id              = data.cloudflare_zone.gateway.zone_id
  team_name            = var.team_name
  identity_provider_id = var.staff_identity_provider_id
}
