output "gateway_config" {
  description = "Non-secret edge inputs for the existing internal runtime profile."
  value = {
    hostname        = var.hostname
    widget_hostname = var.widget_hostname
    staff           = var.staff
    support_email   = var.support_email
  }
}
output "host_secrets" {
  description = "Connector token; deliver through the protected host-secret route, never logs."
  sensitive   = true
  value       = module.edge.host_secrets
}
