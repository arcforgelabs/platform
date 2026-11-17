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
  description = "Sender of sign-in mail, on the sign-in host so that people see one name for the page and the mail. Cloudflare Email Service or Amazon SES sends it (var.mail_relay)."
  default     = "noreply@accounts.arcforge.au"

  validation {
    condition     = endswith(var.mail_from, "@${var.issuer_host}")
    error_message = "Send from an address on the sign-in host: that is the onboarded sending subdomain."
  }
}

variable "mail_token" {
  type        = string
  sensitive   = true
  description = "Cloudflare API token with Email Sending Write on this account only: the SMTP password for smtp.mx.cloudflare.net while mail_relay is cloudflare (the user name is the literal api_token). Minted on prod-forge-gateway with mint-token into OpenBao secret/keycloak-customer/mail; `platform-keycloak realm` sets it as TF_VAR_mail_token. Keycloak keeps it in its realm, and it sits in this stack's encrypted state."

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

# Its own variable, so the account page client is made without the
# confidential console client that console_hostname turns on. Same default
# as tofu/console var.hostname.
variable "account_page_hostname" {
  type        = string
  description = "The console address that the console's account page returns to (tofu/console var.hostname). Empty: no account page client."
  default     = "platform.arcforge.au"

  validation {
    condition     = var.account_page_hostname == "" || can(regex("^[a-z0-9.-]+$", var.account_page_hostname))
    error_message = "Give a host name only, for example platform.arcforge.au."
  }
}

variable "recovery_codes_enabled" {
  type        = bool
  description = "Let people in the arcforge realm set up and renew their own recovery codes, as a second factor if they lose their authenticator. Never forced. false turns the option off for everyone."
  default     = true
}

# ---- Amazon SES in Sydney (mail-ses.tf) ----
# scripts/aws/ses-mail builds the SES side in AWS (no AWS provider here, so
# no Keycloak run needs an AWS sign-in). tofu/keycloak-host adds its DNS
# records. This stack has only the switch.

variable "mail_relay" {
  type        = string
  description = "Where Keycloak sends sign-in mail: ses (Amazon SES Sydney on port 2587, which hosts do not block; used once the SES SMTP key is placed, Cloudflare until then) or cloudflare (smtp.mx.cloudflare.net:465)."
  default     = "ses"

  validation {
    condition     = contains(["cloudflare", "ses"], var.mail_relay)
    error_message = "mail_relay is cloudflare or ses."
  }
}

variable "ses_smtp_username" {
  type        = string
  sensitive   = true
  description = "The SES SMTP user name (the access key id of IAM user keycloak-ses-smtp). `scripts/aws/ses-mail smtp-key` places it in plan/ and apply/keycloak.env. Empty until then."
  default     = ""

  validation {
    condition     = var.ses_smtp_username == "" || can(regex("^AKIA[A-Z0-9]{16}$", var.ses_smtp_username))
    error_message = "The SES SMTP user name is an AKIA access key id."
  }
}

variable "ses_smtp_password" {
  type        = string
  sensitive   = true
  description = "The SES SMTP password for Sydney, made from that key by `scripts/aws/ses-mail smtp-key` and placed next to the user name. Register row keycloak-ses-smtp-key."
  default     = ""

  validation {
    condition     = var.ses_smtp_password == "" || can(regex("^[A-Za-z0-9+/]{44}$", var.ses_smtp_password))
    error_message = "The SES SMTP password is 44 base64 characters."
  }
}
