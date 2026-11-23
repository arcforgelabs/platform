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
    tunnel_token = local.tunnel_token
  }
}

output "voice_hostname" {
  value = var.voice_hostname
}

output "ssh_hostname" {
  description = "Empty when the host has no SSH route through the tunnel."
  value       = var.ssh_hostname
}

output "ssh_ca_public_key" {
  description = "Not secret. sshd trusts it for support sessions. Empty without an SSH route."
  value       = one(cloudflare_zero_trust_access_short_lived_certificate.ssh[*].public_key)
}

output "support_open" {
  value = local.support_open
}

output "support_ssh_expiry" {
  description = "The grant end as OpenSSH expiry-time (YYYYMMDDhhmmss, UTC) while the grant is open; empty otherwise. The host refuses support certificates after it, with no run needed."
  value       = local.support_open && var.support_until != "always" ? formatdate("YYYYMMDDhhmmss", var.support_until) : ""
}

output "hooks_hostname" {
  value = var.hooks_hostname
}
