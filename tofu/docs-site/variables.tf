variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/docs-site.sops.yaml. platform-tofu sets it; never type it."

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

variable "zone_name" {
  type        = string
  description = "The zone that holds the docs address."
  default     = "arcforge.au"
}

variable "hostname" {
  type        = string
  description = "The docs address."
  default     = "docs.arcforge.au"
}

variable "serve_hostname" {
  type        = bool
  description = "Attach the Worker to the docs address. Keep false until the old Help Centre's A record for docs.arcforge.au is deleted (infrastructure#442): the custom domain cannot share the name with it."
  default     = false
}

variable "docs_repository" {
  type        = string
  description = "The repo in arcforgelabs that builds the site and uploads it (its r2-pages workflow)."
  default     = "docs"
}
