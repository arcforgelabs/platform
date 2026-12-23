variable "boot_ticket" {
  default     = null
  type        = object({ digest = string, issued = string, key_id = string, session_token = string, signature = string })
  sensitive   = true
  description = "Private parameters for the single-object 900 second R2 GET. No secret signing key."
  validation {
    condition = var.boot_ticket == null ? true : (
      can(regex("^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$", var.boot_ticket.issued)) &&
      can(formatdate("YYYY", var.boot_ticket.issued)) &&
      can(regex("^[a-zA-Z0-9_-]{16,128}$", var.boot_ticket.key_id)) &&
      can(regex("^[a-zA-Z0-9._~+/=-]{16,}$", var.boot_ticket.session_token)) &&
      length(var.boot_ticket.session_token) <= 2048 &&
      can(regex("^[0-9a-f]{64}$", var.boot_ticket.digest)) &&
      can(regex("^[0-9a-f]{64}$", var.boot_ticket.signature))
    )
    error_message = "Malformed recovery delivery."
  }
}

variable "state_passphrase" {
  ephemeral   = true
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/writer-restore.sops.yaml. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "linode_token" {
  ephemeral   = true
  type        = string
  sensitive   = true
  description = "Linode token that may write Linodes and firewalls. From apply/writer-restore.env (TF_VAR_linode_token); a plan gets a read-only one."
}
