output "issuer" {
  description = "The OpenID issuer every app trusts."
  value       = local.issuer
}

output "access_identity_provider_id" {
  description = "The Cloudflare Access login method a customer file names as login: zitadel."
  value       = cloudflare_zero_trust_access_identity_provider.zitadel.id
}

output "organization_id" {
  description = "Arc Forge's own Zitadel organisation."
  value       = zitadel_org.arcforge.id
}

output "project_id" {
  description = "The project each customer organisation gets a grant of."
  value       = zitadel_project.claws.id
}

output "portal_client_id" {
  description = "The portal app's client id, once portal_hostname is set."
  # A client id is public; the provider marks it sensitive with the secret.
  value = nonsensitive(one(zitadel_application_oidc.portal[*].client_id))
}
