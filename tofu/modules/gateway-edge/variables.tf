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
# Signed app webhooks (HubSpot, customer file `hubspot: true`). Empty: no
# webhook route. HubSpot cannot pass Access, so this host has no Access app:
# only the exact path /hubspot/webhook reaches the Gateway, and the HubSpot
# plugin checks each request's HubSpot v3 signature before it acts.
variable "hooks_hostname" {
  type    = string
  default = ""
  validation {
    condition     = var.hooks_hostname == "" || !contains([var.hostname, var.widget_hostname, var.ssh_hostname, var.voice_hostname], var.hooks_hostname)
    error_message = "The webhook route needs its own hostname."
  }
}
# The shared Access service token that lets the gateway's build runs in.
variable "build_service_token_id" {
  type    = string
  default = ""
}

# The customer's support grant: the RFC 3339 time it ends.
# While it is in the future, Access lets support reach the SSH route (the
# host itself refuses support after this time). Null: no grant. Internal
# callers set "always": support also on the UI, as before.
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
