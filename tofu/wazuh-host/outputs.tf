output "instance_id" {
  value = vultr_instance.wazuh.id
}

output "main_ip" {
  description = "Public IPv4 address for owners of outbound allowlists. Inbound access stays closed."
  value       = vultr_instance.wazuh.main_ip
}

output "fqdn" {
  description = "Tailnet name. Agents send to <fqdn>:1514; the dashboard is https://<fqdn>/."
  value       = "${var.label}.${var.tailnet_domain}"
}

output "firewall_group_id" {
  value = vultr_firewall_group.wazuh.id
}

output "tailnet_key_id" {
  description = "Id of the one-off join key (not the key)."
  value       = tailscale_tailnet_key.join.id
}
