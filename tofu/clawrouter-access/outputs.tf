output "people_aud" {
  description = "Access audience tag of the dashboard app. The router checks Access tokens against its configured audience; its owner sets it at the Deploy record."
  value       = cloudflare_zero_trust_access_application.people.aud
}

output "admin_aud" {
  description = "Access audience tag of the admin interface app."
  value       = cloudflare_zero_trust_access_application.admin.aud
}

# The gateway's admin.json needs these. Sensitive: platform-tofu prints them
# only with `output -raw <name>` on the gateway, never into a log.
output "gateway_access_client_id" {
  description = "CF-Access-Client-Id header for the gateway's router jobs."
  value       = cloudflare_zero_trust_access_service_token.gateway.client_id
}

output "gateway_access_client_secret" {
  description = "CF-Access-Client-Secret header for the gateway's router jobs."
  value       = cloudflare_zero_trust_access_service_token.gateway.client_secret
  sensitive   = true
}
