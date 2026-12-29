# Preserve the original pilot resource addresses. The home tunnel has no public ingress.
# All HTTP and WebSocket traffic goes through the Platform Worker.
variable "self_hosted_pilot" {
  type = object({
    account = string
    id      = string
    owner   = string
  })
  description = "Existing pairing and Owner email for the Local Gateway browser pilot."
  default     = null

  validation {
    condition = var.self_hosted_pilot == null ? true : (
      can(regex("^c[0-9a-hjkmnp-tv-z]{5}$", var.self_hosted_pilot.account)) &&
      can(regex("^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", var.self_hosted_pilot.id)) &&
      can(regex("^[^ @]+@[^ @]+$", var.self_hosted_pilot.owner))
    )
    error_message = "Set an existing account, enrollment and pilot Owner email."
  }
}

variable "local_gateways" {
  description = "Additional isolated Gateways keyed by existing enrollment UUID. Each needs its own Linux guest or container with private storage."
  type = map(object({
    account = string
    owner   = string
  }))
  default  = {}
  nullable = false

  validation {
    condition = !contains(keys(var.local_gateways), "1fb31776-d9cc-4809-ba62-67d0c75da2ab") && alltrue([for id, gateway in var.local_gateways : (
      can(regex("^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", id)) &&
      can(regex("^c[0-9a-hjkmnp-tv-z]{5}$", gateway.account)) &&
      can(regex("^[^ @]+@[^ @]+$", gateway.owner))
    )])
    error_message = "Provide a valid enrollment, account and Owner email for each Local Gateway."
  }
}

# One independently removable route for the verified Target 2 Test enrollment.
# Keep the existing pilot and the First Reply map at their original addresses.
variable "harbor_owner" {
  type        = string
  default     = null
  description = "Approved Target 2 Test owner for Harbor. Leave unset outside this rollout."
  validation {
    condition     = var.harbor_owner == null ? true : can(regex("^[^ @]+@[^ @]+[.][^ @]+$", var.harbor_owner))
    error_message = "Use the approved owner email."
  }
}

locals {
  additional_gateways = merge(var.local_gateways, var.harbor_owner == null ? {} : {
    "1fb31776-d9cc-4809-ba62-67d0c75da2ab" = { account = "cmanat", owner = var.harbor_owner }
  })
  pilot = merge(var.self_hosted_pilot == null ? {} : { pilot = var.self_hosted_pilot }, {
    for id, gateway in local.additional_gateways : id => merge(gateway, { id = id })
  })
  binding_suffix = { for key, gateway in local.pilot : key => key == "pilot" ? "" : "_${replace(gateway.id, "-", "")}" }

  pilot_hosts = { for key, config in local.pilot : key => "${config.id}-local.${var.claw_zone_name}" }
}

data "cloudflare_zone" "self_hosted" {
  for_each = local.pilot
  filter = {
    name = var.claw_zone_name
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
        length(distinct(values(local.pilot_hosts))) == length(local.pilot_hosts) &&
        var.claw_zone_name != var.zone_name &&
        !endswith(var.claw_zone_name, ".${var.zone_name}") &&
        !endswith(var.zone_name, ".${var.claw_zone_name}") &&
        local.accounts_on &&
        var.console_bundle_dir != ""
      )
      error_message = "The pilot needs an agent DNS zone separate from the console, live account lookups and the console Worker bundle."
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
  name       = "Local Gateway pilot Owner"
  decision   = "allow"
  include    = [{ email = { email = lower(each.value.owner) } }]
}

resource "cloudflare_zero_trust_access_application" "self_hosted_owner" {
  for_each = local.pilot

  account_id                 = var.account_id
  name                       = "Local Gateway pilot"
  type                       = "self_hosted"
  domain                     = local.pilot_hosts[each.key]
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
  name       = "Local Gateway pilot readiness reports"
  duration   = "2160h"
}

resource "cloudflare_zero_trust_access_policy" "self_hosted_report" {
  for_each = local.pilot

  account_id = var.account_id
  name       = "Local Gateway pilot readiness token only"
  decision   = "non_identity"
  include    = [{ service_token = { token_id = cloudflare_zero_trust_access_service_token.self_hosted_report[each.key].id } }]
}

resource "cloudflare_zero_trust_access_application" "self_hosted_report" {
  for_each = local.pilot

  account_id           = var.account_id
  name                 = "Local Gateway pilot readiness endpoint"
  type                 = "self_hosted"
  domain               = "${var.hostname}/api/self-hosted/report${each.key == "pilot" ? "" : "/${each.key}"}"
  app_launcher_visible = false
  session_duration     = "15m"
  policies             = [{ id = cloudflare_zero_trust_access_policy.self_hosted_report[each.key].id, precedence = 1 }]
}

locals {
  self_hosted_bindings = concat(length(local.additional_gateways) == 0 ? [] : [
    { type = "plain_text", name = "SELF_HOSTED_IDS", text = join(",", keys(local.additional_gateways)) }
    ], flatten([for key, pilot in local.pilot : [
      { type = "vpc_service", name = "SELF_HOSTED_ORIGIN${local.binding_suffix[key]}", service_id = cloudflare_connectivity_directory_service.self_hosted[key].service_id },
      { type = "plain_text", name = "SELF_HOSTED_PUBLIC_HOST${local.binding_suffix[key]}", text = local.pilot_hosts[key] },
      { type = "plain_text", name = "SELF_HOSTED_PILOT${local.binding_suffix[key]}", text = jsonencode({
        account  = pilot.account
        id       = pilot.id
        hostname = local.pilot_hosts[key]
        audience = cloudflare_zero_trust_access_application.self_hosted_owner[key].aud
        email    = lower(pilot.owner)
      }) },
      { type = "plain_text", name = "SELF_HOSTED_REPORT_AUD${local.binding_suffix[key]}", text = cloudflare_zero_trust_access_application.self_hosted_report[key].aud },
      { type = "secret_text", name = "SELF_HOSTED_REPORT_CLIENT_ID${local.binding_suffix[key]}", text = cloudflare_zero_trust_access_service_token.self_hosted_report[key].client_id },
  ]]))
}

resource "cloudflare_workers_custom_domain" "self_hosted" {
  for_each = local.pilot

  account_id = var.account_id
  zone_id    = data.cloudflare_zone.self_hosted[each.key].zone_id
  hostname   = local.pilot_hosts[each.key]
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
    account = var.self_hosted_pilot.account
    id      = var.self_hosted_pilot.id
    tunnel_token = base64encode(jsonencode({
      a = var.account_id
      t = cloudflare_zero_trust_tunnel_cloudflared.self_hosted["pilot"].id
      s = random_id.self_hosted_tunnel["pilot"].b64_std
    }))
    report_id     = cloudflare_zero_trust_access_service_token.self_hosted_report["pilot"].client_id
    report_secret = cloudflare_zero_trust_access_service_token.self_hosted_report["pilot"].client_secret
  }
}

output "local_gateway_credentials" {
  description = "Per-enrollment credentials. Deliver only the matching entry through the approved secret channel."
  sensitive   = true
  value = { for id, gateway in local.additional_gateways : id => {
    account    = gateway.account
    enrollment = id
    tunnel_token = base64encode(jsonencode({
      a = var.account_id
      t = cloudflare_zero_trust_tunnel_cloudflared.self_hosted[id].id
      s = random_id.self_hosted_tunnel[id].b64_std
    }))
    report_id     = cloudflare_zero_trust_access_service_token.self_hosted_report[id].client_id
    report_secret = cloudflare_zero_trust_access_service_token.self_hosted_report[id].client_secret
  } }
}
