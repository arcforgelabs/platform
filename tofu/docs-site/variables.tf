variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/docs-site.sops.yaml. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "upload_access_key_id" {
  type        = string
  description = "S3 access key id of the arcforge-docs-upload token (its token id). platform-tofu sets it from the stack's env file; never type it."

  validation {
    condition     = can(regex("^[0-9a-f]{32}$", var.upload_access_key_id))
    error_message = "The upload access key id is a 32-character token id."
  }
}

variable "upload_secret_access_key" {
  type        = string
  sensitive   = true
  description = "S3 secret access key of the arcforge-docs-upload token (the SHA-256 of its value). platform-tofu sets it from the stack's env file; never type it."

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
  description = "Attach the Worker to the docs address. The custom domain cannot share the name with another record; the old Help Centre's A record is gone (infrastructure#442). False takes the address off the Worker."
  default     = true
}

variable "docs_repository" {
  type        = string
  description = "The repo in arcforgelabs that builds the site and uploads it (its r2-pages workflow)."
  default     = "docs"
}
