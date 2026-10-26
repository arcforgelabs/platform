output "host" {
  description = "Linode label, OS host name and tailnet machine name. Ansible reaches it as this name over MagicDNS, port 2222."
  value       = linode_instance.keycloak.label
}

output "linode_id" {
  value = linode_instance.keycloak.id
}

output "issuer_host" {
  description = "The public sign-in address. The realm issuer is https://<this>/realms/arcforge."
  value       = var.hostname
}

output "tunnel_id" {
  value = cloudflare_zero_trust_tunnel_cloudflared.keycloak.id
}

output "backup_bucket" {
  value = cloudflare_r2_bucket.backups.name
}

# The only way a secret leaves the state. The runner writes it to the
# gateway's root-only /etc/arcforge/secrets/keycloak/host.json, where
# ansible/roles/keycloak reads it.
output "host_secrets" {
  sensitive = true
  value = {
    tunnel_token         = data.cloudflare_zero_trust_tunnel_cloudflared_token.keycloak.token
    r2_access_key_id     = cloudflare_account_token.backups.id
    r2_secret_access_key = sha256(cloudflare_account_token.backups.value)
  }
}
