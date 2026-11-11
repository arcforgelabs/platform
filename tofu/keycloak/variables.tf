variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/keycloak.sops.yaml. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "admin_url" {
  type        = string
  description = "Keycloak's admin address on the tailnet (tailscale serve on prod-keycloak)."
  default     = "https://prod-keycloak.tail652898.ts.net"
}

variable "issuer_host" {
  type        = string
  description = "The public sign-in address, tofu/keycloak-host output issuer_host."
  default     = "accounts.arcforge.au"

  validation {
    condition     = can(regex("^[a-z0-9.-]+\\.[a-z]{2,}$", var.issuer_host))
    error_message = "Give the host name only, with no https:// and no path."
  }
}

variable "account_id" {
  type        = string
  description = "Cloudflare account (the same account as the state buckets)."
  default     = "fdc03af65091401927c0557d895df743"
}

variable "team_name" {
  type        = string
  description = "The Zero Trust team name. Cloudflare Access returns each sign-in to its callback."
  default     = "steep-queen-0096"
}

variable "zone_name" {
  type        = string
  description = "The Cloudflare zone that holds the sign-in host and its mail sending subdomain."
  default     = "arcforge.au"
}

variable "mail_from" {
  type        = string
  description = "Sender of sign-in mail, on the sign-in host so that people see one name for the page and the mail (platform#549). Cloudflare Email Service sends it."
  default     = "noreply@accounts.arcforge.au"

  validation {
    condition     = endswith(var.mail_from, "@${var.issuer_host}")
    error_message = "Send from an address on the sign-in host: that is the onboarded sending subdomain."
  }
}

variable "mail_token" {
  type        = string
  sensitive   = true
  description = "Cloudflare API token with Email Sending Write on this account only: the SMTP password for smtp.mx.cloudflare.net (the user name is the literal api_token). Minted on prod-forge-gateway with mint-token into OpenBao secret/keycloak-customer/mail; `platform-keycloak realm` sets it as TF_VAR_mail_token. Keycloak keeps it in its realm, and it sits in this stack's encrypted state."

  validation {
    condition     = length(var.mail_token) > 0
    error_message = "Give the Email Sending token. Without it Keycloak cannot send sign-in mail."
  }
}

variable "console_hostname" {
  type        = string
  description = "The Platform console address, for example platform.arcforge.au. Empty: no console client is made."
  default     = ""
}

variable "recovery_codes_enabled" {
  type        = bool
  description = "Let people in the arcforge realm set up and renew their own recovery codes, as a second factor if they lose their authenticator. Never forced. false turns the option off for everyone."
  default     = true
}
