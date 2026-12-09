# Explicit edge identity; host placement and customer IDs belong to callers.
variable "name" {
  type = string
}
variable "hostname" {
  type = string
}
variable "widget_hostname" {
  type = string
  validation {
    condition     = var.widget_hostname != var.hostname
    error_message = "The widget renderer must use a separate hostname outside the Access application."
  }
}
variable "tunnel_name" {
  type = string
}
variable "backup_bucket" {
  type = string
}
variable "dns_comment" {
  type = string
}
variable "support_group_id" {
  type = string
}
variable "account_id" {
  type = string
}
variable "zone_id" {
  type = string
}
variable "team_name" {
  type = string
}
variable "identity_provider_id" {
  type = string
}
variable "staff_email_domain" {
  type    = string
  default = ""
}
variable "staff_emails" {
  type    = list(string)
  default = []
}

# An Arc Forge sign-in account (customers/README.md, version 2): admit
# everyone whose organization claim holds this account ID. The claim is the
# flat list of the person's Keycloak Organizations. Empty: admit by email.
variable "account_claim" {
  type    = string
  default = ""
}

# SSH through the tunnel. Empty: no SSH route (internal hosts,
# which the gateway reaches over the tailnet).
variable "ssh_hostname" {
  type    = string
  default = ""
  validation {
    condition     = var.ssh_hostname == "" || !contains([var.hostname, var.widget_hostname], var.ssh_hostname)
    error_message = "The SSH route needs its own hostname."
  }
}
# Twilio voice webhooks and media streams (docs/plans/customer-phone-numbers.md).
# Empty: no voice route. Twilio cannot pass Access, so this host has no Access
# app: only paths under /voice/ reach the box, and the OpenClaw voice-call
# plugin checks each request's Twilio signature.
variable "voice_hostname" {
  type    = string
  default = ""
  validation {
    condition     = var.voice_hostname == "" || !contains([var.hostname, var.widget_hostname, var.ssh_hostname], var.voice_hostname)
    error_message = "The voice route needs its own hostname."
  }
}
# The host for signed supplier webhooks (<box id>-hooks). Every box gets it at
# build time, also with no webhook plugin on. Empty: no hooks host. Suppliers
# cannot pass Access, so this host has no Access app. The host alone adds only
# its DNS record: a request reaches the Gateway only on a path that
# hook_routes adds, and every other request ends at the tunnel's 404 rule.
variable "hooks_hostname" {
  type    = string
  default = ""
  validation {
    condition     = var.hooks_hostname == "" || !contains([var.hostname, var.widget_hostname, var.ssh_hostname, var.voice_hostname], var.hooks_hostname)
    error_message = "The webhook route needs its own hostname."
  }
}
# One exact path on the hooks host for each supplier whose plugin is on, for
# example ["hubspot"] adds ^/hubspot/webhook$ to the Gateway. The plugin
# checks each request's supplier signature before it acts. Empty: the hooks
# host has no route to the box.
variable "hook_routes" {
  type    = list(string)
  default = []
  validation {
    condition     = alltrue([for s in var.hook_routes : can(regex("^[a-z][a-z0-9-]{0,30}$", s))]) && length(distinct(var.hook_routes)) == length(var.hook_routes)
    error_message = "Each hook route is one lowercase supplier name, once."
  }
  validation {
    condition     = length(var.hook_routes) == 0 || var.hooks_hostname != ""
    error_message = "A hook route needs the hooks host."
  }
}
# The shared Access service token that lets the gateway's build runs in.
variable "build_service_token_id" {
  type    = string
  default = ""
}

variable "ssh_named_support" {
  type        = bool
  default     = false
  description = "Require a named identity for human SSH support."
  validation {
    condition     = !var.ssh_named_support || (var.ssh_hostname != "" && var.support_until != "always")
    error_message = "Named support requires a dedicated SSH hostname and time-limited support."
  }
}

variable "ssh_support_email" {
  type        = string
  sensitive   = true
  default     = null
  description = "Exact sign-in for this SSH app when named support is selected."
  validation {
    condition = var.ssh_support_email == null || (
      var.ssh_named_support &&
      can(regex("^[a-z0-9._+-]+@[a-z0-9.-]+$", var.ssh_support_email))
    )
    error_message = "A support email requires named support and a valid sign-in address."
  }
}

# The legacy customer support grant end as an RFC 3339 time. The host
# enforces customer grant expiry. Null leaves that grant closed. Internal
# callers can use "always" to attach the support policy to the UI.
variable "support_until" {
  type    = string
  default = null
  validation {
    condition     = var.support_until == null || var.support_until == "always" || can(timecmp(var.support_until, "2026-01-01T00:00:00Z"))
    error_message = "support_until is null, \"always\" (internal hosts only) or an RFC 3339 time."
  }
}

# The tunnel secret (base64, at least 32 bytes). Set: the token is built in
# code and never read from the API, so a read-only plan works.
# Null: the tunnel keeps a Cloudflare-made secret and the token is read.
# Known at plan time (the secret itself may not be): true builds the token
# from tunnel_secret, false reads it from the API.
variable "token_from_secret" {
  type    = bool
  default = false
}
variable "tunnel_secret" {
  type      = string
  default   = null
  sensitive = true
  validation {
    condition     = var.token_from_secret ? try(length(var.tunnel_secret) >= 44 && can(regex("^[A-Za-z0-9+/]+=*$", var.tunnel_secret)), false) : var.tunnel_secret == null
    error_message = "With token_from_secret, tunnel_secret is base64 of at least 32 bytes; without it, leave tunnel_secret unset."
  }
}

# Accept the person's WARP sign-in (an enrolled computer, tofu/keycloak
# warp.tf) in place of a browser sign-in. Only identity changes; the same
# Allow policies decide. Customer boxes set it for Connect a computer.
variable "allow_warp" {
  type    = bool
  default = false
}

variable "ssh_group_support" {
  type    = bool
  default = false
  validation {
    condition = !var.ssh_group_support || (
      var.ssh_hostname != "" && var.account_claim != "" &&
      !var.ssh_named_support && var.support_until != "always"
    )
    error_message = "Group support requires a dedicated customer SSH app with Arc Forge sign-in and no named exception."
  }
}

variable "ssh_support_group" {
  type    = object({ id = string })
  default = null
}
