output "instance_id" {
  value = vultr_instance.chatwoot.id
}

output "main_ip" {
  description = "Public IPv4 address for owners of outbound allowlists. Inbound access stays closed."
  value       = vultr_instance.chatwoot.main_ip
}

output "fqdn" {
  description = "Tailnet name. Only the gateway reaches SSH there."
  value       = "${var.label}.${var.tailnet_domain}"
}

output "firewall_group_id" {
  value = vultr_firewall_group.chatwoot.id
}

output "tailnet_key_id" {
  description = "Id of the one-off join key (not the key)."
  value       = tailscale_tailnet_key.join.id
}

output "url" {
  description = "The staff address of Chatwoot."
  value       = "https://${var.hostname}"
}

output "tunnel_id" {
  value = cloudflare_zero_trust_tunnel_cloudflared.chatwoot.id
}

output "access_aud" {
  description = "Audience tag of the Chatwoot Access app (not secret)."
  value       = cloudflare_zero_trust_access_application.chatwoot.aud
}
