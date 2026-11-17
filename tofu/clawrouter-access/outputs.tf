output "console_aud" {
  description = "Access audience tag of the one app. It is the tag of the adopted hand-built app, so the router's configured audience does not change."
  value       = cloudflare_zero_trust_access_application.console.aud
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
# the authenticated read that the rules check needs.
output "access_apps_on_host" {
  description = "Every Access app on the router's host: id, name, paths and policy names."
  value       = local.apps_on_host
}
