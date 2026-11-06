variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "Independent encrypted state passphrase, supplied by platform-tofu."
  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "Use at least 32 characters."
  }
}
variable "linode_token" {
  type        = string
  sensitive   = true
  description = "Scoped Linode key supplied only on prod-forge-gateway."
}
variable "gateway_ssh_public_key" {
  type        = string
  description = "The infrastructure gateway's deploy public key. Never a service-account private key."
}
