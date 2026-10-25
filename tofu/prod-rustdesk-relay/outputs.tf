output "linode_id" {
  value = linode_instance.relay.id
}

output "label" {
  description = "Also the tailnet host name."
  value       = linode_instance.relay.label
}

output "hostname" {
  description = "The name RustDesk clients use for the ID server and the relay."
  value       = var.hostname
}

output "ipv4" {
  value = one(linode_instance.relay.ipv4)
}

output "firewall_id" {
  value = linode_firewall.relay.id
}
