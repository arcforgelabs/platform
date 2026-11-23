output "hostname" {
  value = local.hostname
}

output "voice_hostname" {
  value = local.voice_hostname
}

output "widget_hostname" {
  value = local.widget_hostname
}

output "host" {
  description = "Linode label and OS host name. The host is not on the tailnet."
  value       = module.host.hostname
}

output "ssh_hostname" {
  description = "Ansible reaches sshd through the tunnel at this name (cloudflared access ssh, build service token)."
  value       = local.ssh_hostname
}

output "linode_id" {
  value = module.host.linode_id
}

output "public_ips" {
  description = "The host's public IPv4 and SLAAC IPv6 (no prefix). Its backup key works only from these (tofu/customers README, Backup key)."
  value       = module.host.public_ips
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

# The only way a secret leaves the state. OpenTofu never prints a sensitive
# output: a plan or apply shows "(sensitive value)". Nothing reads it yet;
# the runner step that writes it to the host's secret store is not built
# yet.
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
