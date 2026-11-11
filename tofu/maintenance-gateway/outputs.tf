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
