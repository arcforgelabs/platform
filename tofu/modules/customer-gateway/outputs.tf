output "hostname" {
  value = local.hostname
}

output "widget_hostname" {
  value = local.widget_hostname
}

output "host" {
  description = "Linode label, OS host name and tailnet machine name. Ansible reaches it as this name over MagicDNS, port 2222."
  value       = linode_instance.gateway.label
}

output "linode_id" {
  value = linode_instance.gateway.id
}

output "public_ips" {
  description = "The host's public IPv4 and SLAAC IPv6 (no prefix). Its backup key works only from these (tofu/customers README, Backup key)."
  value       = [one(linode_instance.gateway.ipv4), split("/", linode_instance.gateway.ipv6)[0]]
}

output "tunnel_id" {
  value = cloudflare_zero_trust_tunnel_cloudflared.gateway.id
}

output "access_app_id" {
  value = cloudflare_zero_trust_access_application.gateway.id
}

output "access_aud" {
  description = "The app's audience tag. Not secret: cloudflared and OpenClaw both see it."
  value       = cloudflare_zero_trust_access_application.gateway.aud
}

output "backup_bucket" {
  value = cloudflare_r2_bucket.backups.name
}

# The only way a secret leaves the state. OpenTofu never prints a sensitive
# output: a plan or apply shows "(sensitive value)". Nothing reads it yet;
# the runner step that writes it to the host's secret store is open in
# platform#117.
output "host_secrets" {
  sensitive = true
  value = {
    tunnel_token = data.cloudflare_zero_trust_tunnel_cloudflared_token.gateway.token
  }
}
