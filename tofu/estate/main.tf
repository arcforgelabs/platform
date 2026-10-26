# The estate check (platform#199): read every server in the Linode account
# and the main Vultr account, and sort each one by register.yaml. Read only:
# this stack has data sources and no resource, so an apply changes nothing.
#
# The plan fails on a server that no code names. The `gate` output is true
# when every live server is in code.

variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/estate.sops.yaml. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "customers_dir" {
  type        = string
  description = "Customer files. Each customers/<name>.yaml builds the Linode prod-<name> (tofu/customers)."
  default     = "../../customers"
}

data "linode_instances" "all" {}

data "vultr_instances" "all" {
  # The provider needs a filter. Every status a server can have.
  filter {
    name   = "status"
    values = ["active", "pending", "suspended", "resizing"]
  }
}

locals {
  register = yamldecode(file("${path.module}/register.yaml")).servers

  customer_labels = toset([
    for f in fileset(var.customers_dir, "*.yaml") : "prod-${trimsuffix(f, ".yaml")}"
  ])
}

module "classify" {
  source = "./classify"

  register        = local.register
  customer_labels = local.customer_labels

  live = concat(
    [for i in data.linode_instances.all.instances : { vendor = "linode", label = i.label }],
    [for i in data.vultr_instances.all.instances : { vendor = "vultr", label = i.label }],
  )
}
