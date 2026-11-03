output "url" {
  description = "The A2A endpoint the peer calls."
  value       = "https://${var.hostname}/a2a/v1"
}

# The values the peer and Arc need. Sensitive: platform-tofu prints them only
# with `output -raw <name>` on the gateway, never into a log.
output "peer_token" {
  description = "Arc's channels.a2a.peers.<peer>.token, and the peer's Authorization: Bearer value."
  value       = random_password.peer_token.result
  sensitive   = true
}

output "access_client_id" {
  description = "CF-Access-Client-Id header for the peer."
  value       = cloudflare_zero_trust_access_service_token.peer.client_id
}

output "access_client_secret" {
  description = "CF-Access-Client-Secret header for the peer."
  value       = cloudflare_zero_trust_access_service_token.peer.client_secret
  sensitive   = true
}
