output "access_team_domain" {
  description = "ACCESS_TEAM_DOMAIN for the console Worker."
  value       = "https://${var.team_name}.cloudflareaccess.com"
}

output "access_aud" {
  description = "ACCESS_AUD for the console Worker: the aud tag of the console's Access app."
  value       = cloudflare_zero_trust_access_application.console.aud
}

output "claws_namespace_id" {
  description = "The KV namespace the Worker binds as CLAWS."
  value       = cloudflare_workers_kv_namespace.claws.id
}

output "url" {
  description = "The console address, once serve_hostname is true and the Worker exists."
  value       = length(cloudflare_workers_custom_domain.console) > 0 ? "https://${var.hostname}/" : null
}
