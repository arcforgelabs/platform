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

# The only way a secret leaves the state. `platform-keycloak keys` copies
# the tunnel token to OpenBao (secret/keycloak-customer/tunnel), and the
# playbook step gives it to ansible/roles/keycloak.
output "host_secrets" {
  sensitive = true
  value = {
    # Same connector format as tofu/modules/gateway-edge.
    tunnel_token = base64encode(jsonencode({
      a = var.account_id
      t = cloudflare_zero_trust_tunnel_cloudflared.keycloak.id
      s = random_bytes.tunnel_secret.base64
    }))
  }
}

output "public_ips" {
  description = "Public addresses (no key). They are the IP lock of the r2-backup key (mint-token --only-ip, Deploy #677 step 5); the state is root-only."
  value = {
    ipv4 = linode_instance.keycloak.ipv4
    ipv6 = linode_instance.keycloak.ipv6
  }
}
