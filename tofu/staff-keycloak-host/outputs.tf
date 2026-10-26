output "instance_id" {
  value = vultr_instance.keycloak.id
}

output "fqdn" {
  description = "Tailnet name. Also the WebAuthn relying party ID and the SAML issuer host."
  value       = "${var.label}.${var.tailnet_domain}"
}

output "url" {
  value = "https://${var.label}.${var.tailnet_domain}:8443"
}

output "firewall_group_id" {
  value = vultr_firewall_group.keycloak.id
}

output "tailnet_key_id" {
  description = "Id of the one-off join key (not the key)."
  value       = tailscale_tailnet_key.join.id
}
