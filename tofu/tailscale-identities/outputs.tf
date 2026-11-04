# Native schema marks key Sensitive; it necessarily exists in encrypted
# state. Only the installed, main-pinned publisher reads this output as root.
output "publication" {
  sensitive   = true
  description = "Active-generation OAuth credentials, streamed directly to Bao; never an envfile or PR artifact."
  value = {
    for destination, c in local.clients : destination => {
      client_id  = tailscale_oauth_client.stack["${destination}/${var.active_generation}"].id
      secret     = tailscale_oauth_client.stack["${destination}/${var.active_generation}"].key
      scopes     = sort(tolist(tailscale_oauth_client.stack["${destination}/${var.active_generation}"].scopes))
      tags       = sort(tolist(tailscale_oauth_client.stack["${destination}/${var.active_generation}"].tags))
      secret_env = c.secret_env
      generation = var.active_generation
    }
  }
}

output "federation_candidate" {
  description = "Public candidate identity, not a successful token-exchange receipt."
  value = var.enable_github_plan_federation ? {
    client_id = tailscale_federated_identity.logs_plan[0].id
    audience  = tailscale_federated_identity.logs_plan[0].audience
    issuer    = tailscale_federated_identity.logs_plan[0].issuer
    subject   = tailscale_federated_identity.logs_plan[0].subject
  } : null
}
