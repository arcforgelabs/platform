variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "The rehearsal stack's OpenTofu state encryption passphrase."
  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "linode_token" {
  type        = string
  sensitive   = true
  description = "The rehearsal stack's scoped Linode token on the gateway."
}

variable "keycloak_rehearsal" {
  type = object({
    gateway_ssh_public_key = string
    gateway_ipv4           = string
    expires_at             = string
    run_id                 = string
  })
  default     = null
  description = "One short rehearsal window and its dedicated gateway SSH identity. Null removes the rehearsal resources."
  validation {
    condition = var.keycloak_rehearsal == null ? true : (
      can(regex("^ssh-ed25519 AAAA[A-Za-z0-9+/]+={0,2}( [A-Za-z0-9@._-]+)?$", var.keycloak_rehearsal.gateway_ssh_public_key)) &&
      can(cidrnetmask("${var.keycloak_rehearsal.gateway_ipv4}/32")) &&
      can(formatdate("YYYY-MM-DD", var.keycloak_rehearsal.expires_at)) &&
      can(regex("^[a-f0-9]{12}$", var.keycloak_rehearsal.run_id))
    )
    error_message = "Set one Ed25519 public key, one gateway IPv4 address, an RFC3339 expiry and a 12-digit hexadecimal lease ID."
  }
}
