output "linode_id" {
  value = linode_instance.node.id
}

output "label" {
  description = "Also the tailnet host name. Ansible reaches it as this name over MagicDNS."
  value       = linode_instance.node.label
}

output "firewall_id" {
  value = linode_firewall.node.id
}

output "tailnet_key_id" {
  description = "Id of the one-off join key (not the key)."
  value       = tailscale_tailnet_key.join.id
}
