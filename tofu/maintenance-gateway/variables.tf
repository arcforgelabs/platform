variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "Independent encrypted state passphrase, supplied by platform-tofu."
  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "Use at least 32 characters."
  }
}
variable "linode_token" {
  type        = string
  sensitive   = true
  description = "Scoped Linode key supplied only on prod-forge-gateway."
}
variable "gateway_ssh_public_key" {
  type        = string
  description = "The infrastructure gateway's deploy public key. Never a service-account private key."
}

variable "account_id" {
  type    = string
  default = "fdc03af65091401927c0557d895df743"
}
variable "zone_name" {
  type    = string
  default = "arcforge.au"
}
variable "hostname" {
  type    = string
  default = "aegis.arcforge.au"
  validation {
    condition     = endswith(var.hostname, ".${var.zone_name}")
    error_message = "The Gateway hostname must belong to the reviewed zone."
  }
}
variable "widget_hostname" {
  type    = string
  default = "aegis-widgets.arcforge.au"
  validation {
    condition     = endswith(var.widget_hostname, ".${var.zone_name}") && var.widget_hostname != var.hostname
    error_message = "Widgets need a separate hostname in the reviewed zone."
  }
}
variable "team_name" {
  type    = string
  default = "steep-queen-0096"
}
variable "staff_identity_provider_id" {
  type        = string
  description = "Operator-reviewed existing Arc Forge application OIDC integration ID. Verified against the public application issuer/client contract; never private infrastructure Keycloak or OTP. This stack creates no IdP."
  nullable    = false
  validation {
    condition     = trimspace(var.staff_identity_provider_id) != ""
    error_message = "Supply the reviewed Arc Forge application OIDC integration ID."
  }
}
variable "staff" {
  type        = object({ emails = list(string) })
  description = "Explicit individual Arc Forge staff allowlist, also supplied to the runtime. Aegis is guest-free; no domain-wide admission or Tier-0 identity."
  validation {
    condition = length(var.staff.emails) > 0 && length(distinct(var.staff.emails)) == length(var.staff.emails) && alltrue([for e in var.staff.emails :
      can(regex("^[a-z0-9][a-z0-9._+-]*@arcforge[.]au$", e)) && e != "identity@arcforge.au"
    ])
    error_message = "Supply individual lowercase Arc Forge staff emails only. Guests and identity@ cannot enter Aegis; the domain itself grants nothing."
  }
}
variable "support_email" {
  type        = string
  description = "Support operator already present in the staff allowlist; no additional admission."
  validation {
    condition     = contains(var.staff.emails, var.support_email)
    error_message = "The maintenance support operator must already be in staff.emails."
  }
}

# Console-driven access (thread "Use Platform console for our own boxes").
# Aegis is a box of the Arc Forge account (tofu/keycloak internal.tf). On:
# Cloudflare Access admits the members of that account by their organization
# claim, and the box's user list is its Keycloak box groups, which an Owner
# or Admin sets in the Platform console. The staff list above is then not
# used. Off: the explicit staff list, as before.
variable "account_access" {
  type        = bool
  description = "Admit the Arc Forge account's members and take the user list from the console. Turn on only after the box's user list is set in the console: an empty list stops the Gateway run."
  default     = false
}
locals {
  # Fixed for ever. The account is tofu/keycloak local.internal_account_id;
  # the box ID is from scripts/customers/client-id new --box and is reserved
  # there and listed in tofu/console internal.tf.
  box = { account = "c235hc", id = "bhkbde" }
}
