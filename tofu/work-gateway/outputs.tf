output "server_id" {
  description = "The Vultr bare metal server id after an approved build."
  value       = vultr_bare_metal_server.work.id
}

output "main_ip" {
  description = "The public IPv4 address. Inbound traffic to it is dropped by the host firewall."
  value       = vultr_bare_metal_server.work.main_ip
}

output "fqdn" {
  description = "The tailnet host name. OpenSSH uses port 2222 as arcforge."
  value       = "${var.label}.${var.tailnet_domain}"
}

output "tailnet_key_id" {
  description = "The one-time join key id. This output does not contain the key."
  value       = tailscale_tailnet_key.join.id
}

output "gateway_config" {
  description = "Non-secret edge inputs for the existing internal runtime profile."
  value = merge({
    hostname        = var.hostname
    widget_hostname = var.widget_hostname
    staff           = var.account_access ? { emails = [] } : var.staff
    support_email   = var.support_email
    },
    # With box: platform-customer-gateway reads the staff list from the box's
    # Keycloak groups at each run.
    var.account_access ? { box = local.box } : {},
  )
}
output "host_secrets" {
  description = "Connector token; deliver through the protected host-secret route, never logs."
  sensitive   = true
  value       = module.edge.host_secrets
}
