variable "vultr_api_key" {
  type        = string
  sensitive   = true
  default     = null
  nullable    = true
  description = "Read-only Vultr key from plan custody; null retains the provider VULTR_API_KEY environment fallback for apply."
}

variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's state passphrase from secrets/tofu-state/work-gateway.sops.yaml. platform-tofu sets it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "label" {
  type        = string
  description = "The Haven successor's Vultr label and tailnet host name (platform#792). It runs beside prod-arc-haven until the cut-over."
  default     = "prod-arc-haven-02"

  validation {
    condition     = var.label == "prod-arc-haven-02"
    error_message = "This stack owns prod-arc-haven-02 only."
  }
}

variable "tailnet_tag" {
  type        = string
  description = "Haven's tailnet tag. The join key and first boot use it."
  default     = "tag:openclaw-gateway"

  validation {
    condition     = var.tailnet_tag == "tag:openclaw-gateway"
    error_message = "The Haven successor joins with Haven's tag only."
  }
}

variable "tailnet_domain" {
  type        = string
  description = "The Arc Forge tailnet name suffix."
  default     = "tail652898.ts.net"

  validation {
    condition     = can(regex("^[a-z0-9-]+\\.ts\\.net$", var.tailnet_domain))
    error_message = "Use a Tailscale domain, such as tail652898.ts.net."
  }
}

variable "region" {
  type        = string
  description = "Vultr Sydney."
  default     = "syd"
}

variable "plan" {
  type        = string
  description = "Bare metal: AMD EPYC 4245P, 6 cores and 12 threads, 32 GB, 2 x 960 GB NVMe, US$295 a month (Vultr /v2/plans-metal, 4 November 2026). NVMe in place of the SATA SSD plan vbm-6c-32gb, for SQLite write waits (platform#792)."
  default     = "vbm-6c-32gb-amd"
}

variable "os_id" {
  type        = number
  description = "Ubuntu 26.04 LTS x64. Vultr public /v2/os lists id 2760 (29 October and 4 November 2026)."
  default     = 2760
}

variable "tailscale_version" {
  type        = string
  description = "The Tailscale package version installed at first boot."
  default     = "1.104.4"

  validation {
    condition     = can(regex("^[0-9]+\\.[0-9]+\\.[0-9]+$", var.tailscale_version))
    error_message = "Use a Tailscale version such as 1.104.4."
  }
}

variable "gateway_ssh_public_key" {
  type        = string
  description = "The gateway deploy public key. Only arcforge accepts it, over the tailnet on port 2222."

  validation {
    condition     = can(regex("^ssh-ed25519 [A-Za-z0-9+/]+={0,2}( [^\\r\\n]+)?$", var.gateway_ssh_public_key))
    error_message = "Use one Ed25519 public key on one line."
  }
}

# Team UI domain approved by Samuel, 8 November 2026. Widget/staff inputs remain required.
variable "account_id" {
  type    = string
  default = "fdc03af65091401927c0557d895df743"
}
variable "zone_name" {
  type    = string
  default = "arcforge.space"
  validation {
    condition     = var.zone_name == "arcforge.space"
    error_message = "RoboForge uses only the arcforge.space managed-environment zone."
  }
}
variable "hostname" {
  type        = string
  description = "Approved new RoboForge UI; the old team.arcforge.au Gateway stays in place."
  default     = "team.arcforge.space"
  validation {
    condition     = var.hostname == "team.arcforge.space"
    error_message = "The new RoboForge Gateway uses team.arcforge.space only."
  }
}
variable "widget_hostname" {
  type        = string
  description = "Required separate widget hostname in arcforge.space; Samuel selected team-widgets.arcforge.space."
  validation {
    condition     = can(regex("^([a-z0-9]|[a-z0-9][a-z0-9-]{0,61}[a-z0-9])[.]arcforge[.]space$", var.widget_hostname)) && var.widget_hostname != var.hostname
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
  description = "Explicit individual Arc Forge staff allowlist, also supplied to the runtime. RoboForge is staff-only; no domain-wide admission or Tier-0 identity."
  validation {
    condition = length(var.staff.emails) > 0 && length(distinct(var.staff.emails)) == length(var.staff.emails) && alltrue([for e in var.staff.emails :
      can(regex("^[a-z0-9][a-z0-9._+-]*@arcforge[.]au$", e)) && e != "identity@arcforge.au"
    ])
    error_message = "Supply individual lowercase Arc Forge staff emails only. Guests and identity@ cannot enter this team app; the domain itself grants nothing."
  }
}
variable "support_email" {
  type        = string
  description = "Support operator already present in the staff allowlist; no additional admission."
  validation {
    condition     = contains(var.staff.emails, var.support_email)
    error_message = "The team support operator must already be in staff.emails."
  }
}

# Console-driven access (thread "Use Platform console for our own boxes").
# RoboForge is a box of the Arc Forge account (tofu/keycloak internal.tf). On:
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
  box = { account = "c235hc", id = "bvmb6e" }
}
