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
  description = "Sender of sign-in mail, on the sign-in host so that people see one name for the page and the mail (platform#549). Cloudflare Email Service or Amazon SES sends it (var.mail_relay)."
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

variable "recovery_codes_enabled" {
  type        = bool
  description = "Let people in the arcforge realm set up and renew their own recovery codes, as a second factor if they lose their authenticator. Never forced. false turns the option off for everyone."
  default     = true
}

# ---- Amazon SES in Sydney (mail-ses.tf) ----
# Two applies move sign-in mail: ses_enabled builds the SES side and its name
# records; once SES reads the records back, mail_relay = "ses" points
# Keycloak at it. Each is a pull request and a Deploy record.

variable "ses_enabled" {
  type        = bool
  description = "Build the Amazon SES side: sending identity, seal keys, bounce subdomain, event alerts and the Keycloak mail user. Off: the stack makes no AWS call."
  default     = false
}

variable "mail_relay" {
  type        = string
  description = "Where Keycloak sends sign-in mail: cloudflare (smtp.mx.cloudflare.net:465, platform#549) or ses (Amazon SES Sydney on port 2587, which hosts do not block)."
  default     = "cloudflare"

  validation {
    condition     = contains(["cloudflare", "ses"], var.mail_relay)
    error_message = "mail_relay is cloudflare or ses."
  }
}

variable "aws_mail_account_id" {
  type        = string
  description = "The Amazon Web Services account that runs SES for sign-in mail. Not secret. The provider refuses any other account."
  default     = ""

  validation {
    condition     = var.aws_mail_account_id == "" || can(regex("^[0-9]{12}$", var.aws_mail_account_id))
    error_message = "Give the 12-digit account id, or leave it empty while SES is off."
  }
}

variable "aws_mail_session" {
  type        = string
  sensitive   = true
  description = "A one-hour AWS session for role keycloak-mail-plan (plan file) or keycloak-mail-apply (apply file): base64 of the session JSON with no padding. scripts/aws/ses-mail place puts it in plan/ or apply/keycloak.env. Empty while SES is off."
  default     = ""

  validation {
    condition     = var.aws_mail_session == "" || (length(var.aws_mail_session) >= 200 && length(var.aws_mail_session) <= 6000 && can(regex("^[A-Za-z0-9+/]+$", var.aws_mail_session)))
    error_message = "The session is base64 with no padding, as scripts/aws/ses-mail place writes it."
  }
}

variable "keycloak_source_ips" {
  type        = list(string)
  description = "The public addresses of prod-keycloak (tofu/keycloak-host outputs), as CIDR. The SES mail user can send only from these."
  default     = []
}

variable "samuel_email" {
  type        = string
  description = "Where SES bounce and complaint events go (an SNS email subscription; confirm it once). Not secret, but kept out of git: TF_VAR_samuel_email in plan/ and apply/keycloak.env. Empty: no subscription."
  default     = ""
}

variable "smtp_key_rotation" {
  type        = number
  description = "Raise by one to replace the Keycloak SES mail key (a new IAM access key and SMTP password). Register row keycloak-ses-smtp-key."
  default     = 1
}
