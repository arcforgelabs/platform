# Public signing certificate from the independently verified Staff realm.
# No remote discovery of private endpoints. Deployment is opt-in.
variable "staff_signing_certificate" {
  type    = string
  default = null
  validation {
    condition     = var.staff_signing_certificate == null || can(regex("^-----BEGIN CERTIFICATE-----[A-Za-z0-9+/=\\n]{400,}-----END CERTIFICATE-----$", var.staff_signing_certificate))
    error_message = "Supply only the reviewed public Staff signing certificate in PEM form."
  }
}

locals {
  staff_console = var.staff_signing_certificate != null
  staff_issuer  = "https://prod-staff-keycloak.tail652898.ts.net:8443/realms/staff"
}

resource "cloudflare_zero_trust_access_identity_provider" "staff" {
  count      = local.staff_console ? 1 : 0
  account_id = var.account_id
  name       = "ClawRouter private Staff"
  type       = "saml"
  config = {
    issuer_url       = local.staff_issuer
    sso_target_url   = "${local.staff_issuer}/protocol/saml"
    idp_public_certs = [var.staff_signing_certificate]
    attributes       = ["staff_username"]
    force_authn      = true
  }
}

output "clawrouter_staff_idp" {
  description = "Public provider ID for a separately reviewed ClawRouter Access plan."
  value       = one(cloudflare_zero_trust_access_identity_provider.staff[*].id)
}
