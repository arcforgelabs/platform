output "management_client_secret" {
  description = "Root-only migration handoff to OpenBao; never print to an operator."
  value       = keycloak_openid_client.management.client_secret
  sensitive   = true
}

output "issuer" {
  description = "The OpenID issuer every app trusts, OpenClaw Enterprise included."
  value       = local.issuer
}

output "access_identity_provider_id" {
  description = "The Cloudflare Access login method a customer file names as login: arcforge."
  value       = cloudflare_zero_trust_access_identity_provider.arcforge.id
}

output "realm" {
  value = keycloak_realm.arcforge.realm
}

output "console_client_id" {
  description = "The console client's id, once console_hostname is set. Not secret."
  value       = one(keycloak_openid_client.console[*].client_id)
}

output "console_accounts_client" {
  description = "Root-only hand-off of the console-accounts client to OpenBao secret/keycloak-customer/console-accounts-client (platform-keycloak console-handoff); never print to an operator."
  value = {
    client_id     = keycloak_openid_client.console_accounts.client_id
    client_secret = keycloak_openid_client.console_accounts.client_secret
  }
  sensitive = true
}
