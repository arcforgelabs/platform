variable "console_listing_preserve" {
  type        = any
  default     = []
  description = "Private refreshed inventory for the fixed listing owner only. Empty keeps normal source behavior."

  validation {
    condition = can(concat(var.console_listing_preserve, [])) && can([
      for claw in var.console_listing_preserve : claw.name
    ])
    error_message = "The fixed listing preservation input must be an inventory list."
  }
}

variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/console.sops.yaml. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "account_id" {
  type        = string
  description = "Cloudflare account (the same account as the state buckets)."
  default     = "fdc03af65091401927c0557d895df743"
}

variable "team_name" {
  type        = string
  description = "The Zero Trust team name."
  default     = "arcforgelabs"
}

variable "hostname" {
  type        = string
  description = "The Platform console address (Samuel, 11 Nov 2026; was console.arcforge.au)."
  default     = "platform.arcforge.au"
}

variable "claw_zone_name" {
  type        = string
  description = "The zone of the customer claws (tofu/customers)."
  default     = "arcforge.space"
}

variable "customers_dir" {
  type        = string
  description = "The customer files, one per claw."
  default     = "../../customers"
}

variable "zone_name" {
  type        = string
  description = "The zone that holds the console address."
  default     = "arcforge.au"
}

variable "console_bundle_dir" {
  type        = string
  description = "The bundle built from ui/ (dist/ and dist-worker/), checked by CI. The default is the bundle of this commit (bundle/), since the first deployment; empty means no Worker."
  default     = "bundle"
}

variable "serve_hostname" {
  type        = bool
  description = "Attach the Worker to the console address. The Access app is made first, so the address is never open. true since the first deployment; false takes the address away and keeps the Worker."
  default     = true
}

variable "accounts_url" {
  type        = string
  description = "Keycloak's account pages for the arcforge realm (tofu/keycloak). The console's Sign-in and security page links to Signing in there."
  default     = "https://accounts.arcforge.au/realms/arcforge/account"
}

variable "sentry_dsn" {
  type        = string
  description = "The Sentry project address (DSN) for console error reports (ui/worker/errors.ts). Not a secret: it only lets a sender add events. Empty: the Worker sends no report."
  default     = "https://5ba561f696b449358f652e5a0c7b42c0@o4512102038372352.ingest.us.sentry.io/4512439208378368"

  validation {
    condition     = var.sentry_dsn == "" || can(regex("^https://[0-9a-f]+@[a-z0-9.-]+\\.sentry\\.io/[0-9]+$", var.sentry_dsn))
    error_message = "sentry_dsn is empty or a Sentry address: https://<key>@<host>.sentry.io/<project id>."
  }
}
