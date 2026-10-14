output "linode_id" {
  value = linode_instance.openbao.id
}

output "label" {
  description = "Also the tailnet host name. Ansible reaches it as this name over MagicDNS."
  value       = linode_instance.openbao.label
}

output "firewall_id" {
  value = linode_firewall.openbao.id
}

output "tailnet_key_id" {
  description = "Id of the one-off join key (not the key)."
  value       = tailscale_tailnet_key.join.id
}
