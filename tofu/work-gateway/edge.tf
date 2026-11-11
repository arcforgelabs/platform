# Application sign-in is shared; staff authorization is an explicit allowlist.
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
  name       = "roboforge Arc Forge support"
  include    = [{ email = { email = var.support_email } }]

  # Verify the selected ID against tofu/keycloak, not its mutable display name.
  # The private Tier-0 realm must never be exposed to make this app work.
  lifecycle {
    precondition {
      condition = try(
        local.staff_identity_provider.type == "oidc" &&
        local.staff_identity_provider.config.client_id == "cloudflare-access" &&
        local.staff_identity_provider.config.auth_url == "https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/auth" &&
        local.staff_identity_provider.config.token_url == "https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/token" &&
        local.staff_identity_provider.config.certs_url == "https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/certs" &&
        local.staff_identity_provider.config.pkce_enabled == true &&
        local.staff_identity_provider.config.email_claim_name == "email" &&
        contains(local.staff_identity_provider.config.scopes, "openid") &&
        contains(local.staff_identity_provider.config.scopes, "email"),
        false,
      )
      error_message = "Supply the reviewed Arc Forge application OIDC integration ID: accounts.arcforge.au/realms/arcforge, cloudflare-access client, PKCE and email claims. Private infrastructure identity, SAML and OTP are not application sign-in."
    }
  }
}
module "edge" {
  source           = "../modules/gateway-edge"
  name             = "roboforge"
  hostname         = var.hostname
  widget_hostname  = var.widget_hostname
  tunnel_name      = "roboforge-gw"
  backup_bucket    = "arcforge-team-backups"
  dns_comment      = "RoboForge OpenClaw, tofu/work-gateway"
  staff_emails     = var.account_access ? [] : var.staff.emails
  account_claim    = var.account_access ? local.box.account : ""
  support_group_id = cloudflare_zero_trust_access_group.support.id
  # Internal host: our own staff, no customer grant (platform#986).
  support_until        = "always"
  account_id           = var.account_id
  zone_id              = data.cloudflare_zone.gateway.zone_id
  team_name            = var.team_name
  identity_provider_id = var.staff_identity_provider_id
}
