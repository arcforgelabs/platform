variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/website.sops.yaml. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "upload_access_key_id" {
  type        = string
  description = "S3 access key id of the arcforge-website-upload token (its token id). platform-tofu sets it from the stack's env file; never type it."

  validation {
    condition     = can(regex("^[0-9a-f]{32}$", var.upload_access_key_id))
    error_message = "The upload access key id is a 32-character token id."
  }
}

variable "upload_secret_access_key" {
  type        = string
  sensitive   = true
  description = "S3 secret access key of the arcforge-website-upload token (the SHA-256 of its value). platform-tofu sets it from the stack's env file; never type it."

  validation {
    condition     = can(regex("^[0-9a-f]{64}$", var.upload_secret_access_key))
    error_message = "The upload secret access key is a 64-character SHA-256."
  }
}

variable "account_id" {
  type        = string
  description = "Cloudflare account (the same account as the state buckets)."
  default     = "fdc03af65091401927c0557d895df743"
}

variable "zone_name" {
  type        = string
  description = "The zone that holds the site addresses."
  default     = "arcforge.au"
}

variable "preview_hostname" {
  type        = string
  description = "Optional test address for the website Worker."
  default     = "next.arcforge.au"
}

variable "serve_preview" {
  type        = bool
  description = "Attach the Worker to the test address. False takes the address off."
  default     = false
}

variable "serve_apex" {
  type        = bool
  description = "Attach the Worker to arcforge.au itself: the address switch off Replit. Needs Samuel's go and the Replit A record gone first (README, Address switch). The custom domain cannot share the name with another record."
  default     = true
}

variable "website_repository" {
  type        = string
  description = "The repo in arcforgelabs that builds the site and uploads it (its r2-upload workflow)."
  default     = "website"
}

# ---- Twilio SendGrid (marketing mail; README, Marketing mail) ----

variable "sendgrid_api_key" {
  type        = string
  sensitive   = true
  default     = ""
  description = "The SendGrid key arcforge-website-contacts (Marketing contacts write, suppressions write; it cannot send mail). platform-tofu sets it from plan/ and apply/website.env (place-key TF_VAR_sendgrid_api_key); never type it. Empty: the copy job stays off."

  validation {
    condition     = var.sendgrid_api_key == "" || can(regex("^SG\\.[A-Za-z0-9_-]{22}\\.[A-Za-z0-9_-]{43}$", var.sendgrid_api_key))
    error_message = "A SendGrid API key is SG., a 22-character id, a dot and a 43-character secret."
  }
}

variable "sendgrid_lists" {
  type        = map(string)
  default     = {}
  description = "SendGrid list id for each notify product and for news. Not secret: set in code after the SendGrid set-up."

  validation {
    condition     = alltrue([for k, v in var.sendgrid_lists : contains(["personal", "team-server", "starter", "standard", "pro", "free", "own-cloud", "enterprise", "public-signup", "news"], k) && can(regex("^[0-9a-f-]{36}$", v))])
    error_message = "Keys are a notify product (personal, team-server, starter, standard, pro, free, own-cloud, enterprise, public-signup) or news; values are SendGrid list ids (UUIDs)."
  }
}

variable "sendgrid_sent" {
  type        = list(string)
  default     = []
  description = "Notify products whose one on-sale email has gone out. The consent says \"Email me once\", so the copy job adds no new contacts to those product lists. Add a product in the same pull request that records its send."

  validation {
    condition     = alltrue([for p in var.sendgrid_sent : contains(["personal", "team-server", "starter", "standard", "pro", "free", "own-cloud", "public-signup"], p)])
    error_message = "Each entry is a notify product that has an on-sale email (personal, team-server, starter, standard, pro, free, own-cloud, public-signup)."
  }
}

variable "sendgrid_webhook_key" {
  type        = string
  default     = ""
  description = "The public key of SendGrid's signed event webhook (base64 SPKI). Not secret. Empty: POST /mail-events answers 503."
}

variable "sendgrid_dns_records" {
  type = list(object({
    type  = optional(string, "CNAME")
    name  = string
    value = string
  }))
  default     = []
  description = "The records SendGrid gives for the authenticated domain news.arcforge.au and its link branding (sendgrid.auto.tfvars). Not secret: set in code after the SendGrid set-up."

  validation {
    condition = alltrue([for r in var.sendgrid_dns_records :
      can(regex("^[a-z0-9._-]+\\.news\\.arcforge\\.au$", r.name)) && (
        (r.type == "CNAME" && can(regex("^([a-z0-9.-]+\\.)?(sendgrid\\.net|dcv\\.cloudflare\\.com)$", r.value))) ||
        (r.type == "TXT" && startswith(r.name, "_cf-custom-hostname.") && can(regex("^[0-9a-f-]{36}$", r.value)))
      )
    ])
    error_message = "Each record is a name under news.arcforge.au: a CNAME to sendgrid.net or dcv.cloudflare.com, or the _cf-custom-hostname TXT (a UUID)."
  }
}
