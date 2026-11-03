output "instance_id" {
  description = "The Vultr instance id after an approved build."
  value       = vultr_instance.work.id
}

output "fqdn" {
  description = "The tailnet host name. OpenSSH uses port 2222 as arcforge."
  value       = "${var.label}.${var.tailnet_domain}"
}

output "firewall_group_id" {
  value = vultr_firewall_group.work.id
}

output "tailnet_key_id" {
  description = "The one-time join key id. This output does not contain the key."
  value       = tailscale_tailnet_key.join.id
}
