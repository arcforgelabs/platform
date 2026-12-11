# One reviewed pilot binding. The home tunnel has no public ingress.
# All HTTP and WebSocket traffic goes through the Platform Worker.
variable "self_hosted_pilot" {
  type = object({
    account   = string
    id        = string
    zone_name = string
    owner     = string
  })
  description = "Existing pairing, owner email and isolated DNS zone for the Self-hosted browser pilot."
  default     = null

  validation {
    condition = var.self_hosted_pilot == null ? true : (
      can(regex("^c[0-9a-hjkmnp-tv-z]{5}$", var.self_hosted_pilot.account)) &&
      can(regex("^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", var.self_hosted_pilot.id)) &&
      can(regex("^[a-z0-9.-]+[.][a-z]{2,}$", var.self_hosted_pilot.zone_name)) &&
      can(regex("^[^ @]+@[^ @]+$", var.self_hosted_pilot.owner))
    )
    error_message = "Set an existing account and enrollment, a lowercase DNS zone and the pilot Owner's email."
  }
}

locals {
  pilot = var.self_hosted_pilot == null ? {} : { pilot = var.self_hosted_pilot }
}

data "cloudflare_zone" "self_hosted" {
  for_each = local.pilot
  filter = {
    name = each.value.zone_name
  }
}

resource "random_id" "self_hosted_tunnel" {
  for_each    = local.pilot
  byte_length = 32
  keepers     = { enrollment = each.value.id }
}

resource "cloudflare_zero_trust_tunnel_cloudflared" "self_hosted" {
  for_each = local.pilot

  account_id    = var.account_id
  name          = "self-hosted-${each.value.id}"
  config_src    = "cloudflare"
  tunnel_secret = random_id.self_hosted_tunnel[each.key].b64_std

  lifecycle {
    precondition {
      condition = (
        each.value.zone_name != var.zone_name &&
        !endswith(each.value.zone_name, ".${var.zone_name}") &&
        !endswith(var.zone_name, ".${each.value.zone_name}") &&
        each.value.zone_name != var.claw_zone_name &&
        !endswith(each.value.zone_name, ".${var.claw_zone_name}") &&
        !endswith(var.claw_zone_name, ".${each.value.zone_name}") &&
        local.accounts_on &&
        var.console_bundle_dir != ""
      )
      error_message = "The pilot needs a separate DNS zone, live account lookups and the console Worker bundle."
    }
  }
}

resource "cloudflare_zero_trust_tunnel_cloudflared_config" "self_hosted" {
  for_each = local.pilot

  account_id = var.account_id
  tunnel_id  = cloudflare_zero_trust_tunnel_cloudflared.self_hosted[each.key].id
  config = {
    ingress = [{ service = "http_status:404" }]
  }
}

resource "cloudflare_connectivity_directory_service" "self_hosted" {
  for_each = local.pilot

  account_id = var.account_id
  name       = "self-hosted-${each.value.id}"
  type       = "http"
  http_port  = 18789
  host = {
    ipv4 = "127.0.0.1"
    network = {
      tunnel_id = cloudflare_zero_trust_tunnel_cloudflared.self_hosted[each.key].id
    }
  }
}

resource "cloudflare_zero_trust_access_policy" "self_hosted_owner" {
  for_each = local.pilot

  account_id = var.account_id
  name       = "Self-hosted Gateway pilot Owner"
  decision   = "allow"
  include    = [{ email = { email = lower(each.value.owner) } }]
}

resource "cloudflare_zero_trust_access_application" "self_hosted_owner" {
  for_each = local.pilot

  account_id                 = var.account_id
  name                       = "Self-hosted Gateway pilot"
  type                       = "self_hosted"
  domain                     = "gateway-${each.value.id}.${each.value.zone_name}"
  allowed_idps               = [local.sign_in]
  auto_redirect_to_identity  = true
  app_launcher_visible       = false
  http_only_cookie_attribute = true
  session_duration           = "1h"
  policies                   = [{ id = cloudflare_zero_trust_access_policy.self_hosted_owner[each.key].id, precedence = 1 }]
}

resource "cloudflare_zero_trust_access_service_token" "self_hosted_report" {
  for_each = local.pilot

  account_id = var.account_id
  name       = "Self-hosted Gateway pilot readiness reports"
  duration   = "2160h"
}

resource "cloudflare_zero_trust_access_policy" "self_hosted_report" {
  for_each = local.pilot

  account_id = var.account_id
  name       = "Self-hosted Gateway pilot readiness token only"
  decision   = "non_identity"
  include    = [{ service_token = { token_id = cloudflare_zero_trust_access_service_token.self_hosted_report[each.key].id } }]
}

resource "cloudflare_zero_trust_access_application" "self_hosted_report" {
  for_each = local.pilot

  account_id           = var.account_id
  name                 = "Self-hosted Gateway pilot readiness endpoint"
  type                 = "self_hosted"
  domain               = "${var.hostname}/api/self-hosted/report"
  app_launcher_visible = false
  session_duration     = "15m"
  policies             = [{ id = cloudflare_zero_trust_access_policy.self_hosted_report[each.key].id, precedence = 1 }]
}

locals {
  self_hosted_bindings = flatten([for key, pilot in local.pilot : [
    { type = "vpc_service", name = "SELF_HOSTED_ORIGIN", service_id = cloudflare_connectivity_directory_service.self_hosted[key].service_id },
    { type = "plain_text", name = "SELF_HOSTED_PUBLIC_HOST", text = "gateway-${pilot.id}.${pilot.zone_name}" },
    { type = "plain_text", name = "SELF_HOSTED_PILOT", text = jsonencode({
      account  = pilot.account
      id       = pilot.id
      hostname = "gateway-${pilot.id}.${pilot.zone_name}"
      audience = cloudflare_zero_trust_access_application.self_hosted_owner[key].aud
      email    = lower(pilot.owner)
    }) },
    { type = "plain_text", name = "SELF_HOSTED_REPORT_AUD", text = cloudflare_zero_trust_access_application.self_hosted_report[key].aud },
    { type = "secret_text", name = "SELF_HOSTED_REPORT_CLIENT_ID", text = cloudflare_zero_trust_access_service_token.self_hosted_report[key].client_id },
  ]])
}

resource "cloudflare_workers_custom_domain" "self_hosted" {
  for_each = local.pilot

  account_id = var.account_id
  zone_id    = data.cloudflare_zone.self_hosted[each.key].zone_id
  hostname   = "gateway-${each.value.id}.${each.value.zone_name}"
  service    = cloudflare_workers_script.console["console"].script_name

  depends_on = [
    cloudflare_zero_trust_access_application.self_hosted_owner,
    cloudflare_zero_trust_tunnel_cloudflared_config.self_hosted,
  ]
}

output "self_hosted_pilot_credentials" {
  description = "Scoped tunnel token and report credentials, delivered to the paired Linux user through the approved secret channel."
  sensitive   = true
  value = var.self_hosted_pilot == null ? null : {
    tunnel_token = base64encode(jsonencode({
      a = var.account_id
      t = cloudflare_zero_trust_tunnel_cloudflared.self_hosted["pilot"].id
      s = random_id.self_hosted_tunnel["pilot"].b64_std
    }))
    report_id     = cloudflare_zero_trust_access_service_token.self_hosted_report["pilot"].client_id
    report_secret = cloudflare_zero_trust_access_service_token.self_hosted_report["pilot"].client_secret
  }
}
