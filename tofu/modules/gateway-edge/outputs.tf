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

output "host_secrets" {
  sensitive = true
  value = {
    tunnel_token = data.cloudflare_zero_trust_tunnel_cloudflared_token.gateway.token
  }
}

output "ssh_hostname" {
  description = "Empty when the host has no SSH route through the tunnel."
  value       = var.ssh_hostname
}
