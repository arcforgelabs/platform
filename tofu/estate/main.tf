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

variable "linode_token" {
  type        = string
  sensitive   = true
  description = "Linode personal access token, Linodes read only (TF_VAR_linode_token)."
}

variable "vultr_api_key" {
  type        = string
  sensitive   = true
  description = "Main Vultr account key for a servers-only sub-user (TF_VAR_vultr_api_key)."
}

variable "customers_dir" {
  type        = string
  description = "Customer files. Each customers/<client id>.yaml builds the Linode prod-gw-<client id>-<instance> (tofu/customers)."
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

  # prod-gw-<client id>-<instance>, as tofu/modules/customer-gateway names it (platform#514).
  customer_labels = toset([
    for f in fileset(var.customers_dir, "*.yaml") :
    "prod-gw-${trimsuffix(f, ".yaml")}-${try(yamldecode(file("${var.customers_dir}/${f}")).instance, "01")}"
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
