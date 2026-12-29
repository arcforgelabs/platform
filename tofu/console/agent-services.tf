# Private Worker RPC services, provisioned independently of the web bundle.
# No service bindings are added to existing releases by default.
variable "agent_services" {
  type = object({
    inventory = optional(string)
    activity  = optional(string)
    grants    = optional(string)
  })
  nullable = false
  default  = {}

  validation {
    condition = alltrue([
      for service in values(var.agent_services) :
      service == null || can(regex("^[a-z0-9][a-z0-9-]{0,62}$", service))
    ])
    error_message = "Use private Worker service names for agent services."
  }
}

locals {
  agent_service_bindings = [
    for key, service in var.agent_services : {
      type    = "service"
      name    = "ARC_FORGE_${upper(key)}"
      service = service
    } if service != null
  ]
}
