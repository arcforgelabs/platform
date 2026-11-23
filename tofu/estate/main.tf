# The estate check: read every server in the Linode account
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
  description = "Customer files. Each box in customers/<client id>.yaml builds the Linode prod-gw-<box id>-<instance> (tofu/customers)."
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

  # prod-gw-<box id>-<instance>, as tofu/modules/customer-gateway names it.
  # A version 1 file is one box named by its client ID; a
  # version 2 file lists its boxes (customers/README.md).
  customer_files = {
    for f in fileset(var.customers_dir, "*.yaml") :
    trimsuffix(f, ".yaml") => yamldecode(file("${var.customers_dir}/${f}"))
  }
  # A box with build team-server (Vultr bare metal, tofu/modules/team-server)
  # or team-cloud (Vultr instance, tofu/modules/team-cloud) is on Vultr;
  # every other box is a Linode.
  customer_labels = toset(flatten([
    for k, c in local.customer_files : [
      for b, box in try(c.boxes, { (k) = c }) : "prod-gw-${b}-${try(box.instance, "01")}"
      if !contains(["team-server", "team-cloud"], try(box.build, "standard"))
    ]
  ]))
  customer_metal_labels = toset(flatten([
    for k, c in local.customer_files : [
      for b, box in try(c.boxes, { (k) = c }) : "prod-gw-${b}-${try(box.instance, "01")}"
      if contains(["team-server", "team-cloud"], try(box.build, "standard"))
    ]
  ]))
}

module "classify" {
  source = "./classify"

  register              = local.register
  customer_labels       = local.customer_labels
  customer_metal_labels = local.customer_metal_labels

  live = concat(
    [for i in data.linode_instances.all.instances : { vendor = "linode", label = i.label }],
    [for i in data.vultr_instances.all.instances : { vendor = "vultr", label = i.label }],
  )
}
