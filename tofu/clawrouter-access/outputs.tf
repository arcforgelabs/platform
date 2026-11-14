output "people_aud" {
  description = "Access audience tag of the dashboard app. The router checks Access tokens against its configured audience; its owner sets it at the Deploy record."
  value       = cloudflare_zero_trust_access_application.people.aud
}

output "admin_aud" {
  description = "Access audience tag of the admin interface app."
  value       = cloudflare_zero_trust_access_application.admin.aud
}

# platform-clawrouter reads these two at run time (`platform-tofu output
# tofu/clawrouter-access`, from a pipe) and sends them as the Access headers.
# No file on the gateway holds a copy, and no job prints them.
output "gateway_access_client_id" {
  description = "CF-Access-Client-Id header for the gateway's router jobs."
  value       = cloudflare_zero_trust_access_service_token.gateway.client_id
}

output "gateway_access_client_secret" {
  description = "CF-Access-Client-Secret header for the gateway's router jobs."
  value       = cloudflare_zero_trust_access_service_token.gateway.client_secret
  sensitive   = true
}

# Names, IDs and paths only: no secret. The plan prints this list, which is
# the authenticated read that platform#1173 needs.
output "access_apps_on_host" {
  description = "Every Access app on the router's host: id, name, paths and policy names."
  value       = local.apps_on_host
}
