output "url" {
  description = "The coordinator address, once serve_hostname is true and the Worker exists."
  value       = length(cloudflare_workers_custom_domain.coordinator) > 0 ? "https://${var.hostname}" : null
}

output "owner" {
  description = "The Crabbox owner that every caller and the serve agent share."
  value       = var.owner
}

# The values a caller needs. Sensitive: platform-tofu prints them only with
# `output -raw <name>` on the gateway, into a root-only file.
output "shared_token" {
  description = "CRABBOX_COORDINATOR_TOKEN for callers and the serve agent."
  value       = random_password.shared_token.result
  sensitive   = true
}

output "access_client_id" {
  description = "CRABBOX_ACCESS_CLIENT_ID for callers and the serve agent."
  value       = cloudflare_zero_trust_access_service_token.cli.client_id
}

output "access_client_secret" {
  description = "CRABBOX_ACCESS_CLIENT_SECRET for callers and the serve agent."
  value       = cloudflare_zero_trust_access_service_token.cli.client_secret
  sensitive   = true
}

output "caller_access" {
  description = "Per caller host: CRABBOX_ACCESS_CLIENT_ID and CRABBOX_ACCESS_CLIENT_SECRET."
  value = { for name, t in cloudflare_zero_trust_access_service_token.caller : name => {
    client_id     = t.client_id
    client_secret = t.client_secret
  } }
  sensitive = true
}
