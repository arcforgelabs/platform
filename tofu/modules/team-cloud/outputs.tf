# The same outputs as modules/customer-gateway, so tofu/customers lists both
# kinds of box in one map.
output "hostname" {
  value = local.hostname
}

output "widget_hostname" {
  value = local.widget_hostname
}

output "host" {
  description = "Vultr label and OS host name. The host is not on the tailnet."
  value       = local.reef ? null : vultr_instance.gateway.label
}

output "ssh_hostname" {
  description = "Ansible reaches sshd through the tunnel at this name (cloudflared access ssh, build service token)."
  value       = local.ssh_hostname
}

output "linode_id" {
  description = "Always null: this host is not a Linode."
  value       = null
}

output "server_id" {
  description = "The Vultr instance id."
  value       = local.reef ? null : vultr_instance.gateway.id
}

output "public_ips" {
  description = "The host's public IPv4 (IPv6 is off). Its backup key works only from here."
  value       = try([vultr_instance.gateway.main_ip], [])
}

output "tunnel_id" {
  value = module.edge.tunnel_id
}

output "access_app_id" {
  value = module.edge.access_app_id
}

output "access_aud" {
  description = "The app's audience tag. Not secret: cloudflared and OpenClaw both see it."
  value       = module.edge.access_aud
}

output "backup_bucket" {
  value = module.edge.backup_bucket
}

output "host_secrets" {
  sensitive = true
  value = {
    tunnel_token = module.edge.host_secrets.tunnel_token
  }
}

output "ssh_ca_public_key" {
  description = "Not secret. The openclaw-gateway role makes sshd trust it."
  value       = module.edge.ssh_ca_public_key
}

output "support_open" {
  value = module.edge.support_open
}

output "support_ssh_expiry" {
  value = module.edge.support_ssh_expiry
}

output "box_id" {
  description = "The box ID. Every name above takes it."
  value       = local.box_id
}

output "account" {
  description = "The account (client) ID: the customer file this box comes from."
  value       = var.client_id
}

output "hooks_hostname" {
  value = local.hooks_hostname
}

output "plan" {
  description = "The Vultr plan of the host (platform#814: a bigger size is an in-place resize, up only)."
  value       = local.reef ? null : vultr_instance.gateway.plan
}
