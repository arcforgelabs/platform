# The approved order owns the account, box ID and choice of offer. The
# existing edge owns the tunnel. This module never changes either resource.
variable "order" {
  type = object({
    account_id   = string
    computer_id  = string
    generation   = number
    box_id       = string
    operation_id = string
    offer_id     = string
  })
  nullable = false
  validation {
    condition = (
      can(regex("^c[0-9a-hjkmnp-tv-z]{5}$", var.order.account_id)) &&
      var.order.box_id != "b2ka0z" &&
      can(regex("^b[0-9a-hjkmnp-tv-z]{5}$", var.order.box_id)) &&
      alltrue([for id in [var.order.computer_id, var.order.operation_id] :
      can(regex("^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", id))]) &&
      var.order.generation > 0 && floor(var.order.generation) == var.order.generation &&
      contains(["team", "team-plus", "team-max"], var.order.offer_id)
    )
    error_message = "Select an enrolled computer, a new box, a build operation and a Team size."
  }
}

variable "gateway_ssh_public_key" {
  type = string
  validation {
    condition     = can(regex("^ssh-ed25519 [A-Za-z0-9+/=]+( [^\\r\\n]+)?$", trimspace(var.gateway_ssh_public_key)))
    error_message = "Supply the deployment public key."
  }
}

variable "tunnel_token" {
  type      = string
  sensitive = true
  validation {
    condition     = can(regex("^[A-Za-z0-9+/=_-]+$", var.tunnel_token))
    error_message = "Use only this box's tunnel token."
  }
}

locals {
  host = "prod-gw-${var.order.box_id}-01"
  size = jsondecode(file("${path.module}/../../../ui/gateway-plans.json"))[var.order.offer_id]
}

output "machine" {
  value = merge(var.order, local.size, {
    version     = 1
    build       = "team-cloud"
    host        = local.host
    worktreesGB = 40
    os          = "ubuntu-26.04-amd64"
  })
}

# Deliver only to this guest's first-boot seed via the approved private channel.
output "user_data" {
  sensitive = true
  value = templatefile("${path.module}/../team-server/cloud-init.yaml.tftpl", {
    hostname               = local.host
    gateway_ssh_public_key = trimspace(var.gateway_ssh_public_key)
    cloudflare_apt_key_fpr = "CC94B39C77AE7342A68B89628A682D308D4E5E73" # gitleaks:allow (public key fingerprint)
    tunnel_token           = var.tunnel_token
    metadata_guard         = trimspace(file("${path.module}/../gateway-host/metadata-guard.nft"))
    metadata_guard_unit    = trimspace(file("${path.module}/../gateway-host/arcforge-metadata-guard.service"))
  })
}
