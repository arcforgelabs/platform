output "instance_id" {
  value = vultr_instance.ci.id
}

output "main_ip" {
  description = "Public IPv4 address. Inbound access stays closed; the runners only call out."
  value       = vultr_instance.ci.main_ip
}

output "firewall_group_id" {
  value = vultr_firewall_group.ci.id
}

output "build" {
  description = "The build the box was made from (local.build)."
  value       = terraform_data.build.output
}
