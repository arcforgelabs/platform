module "writer" {
  source = "../modules/gateway-host"

  hostname               = "arcforge-runner-canary-writer"
  tags                   = ["platform", "runner-canary", "temporary"]
  tailnet_tag            = "tag:runner-canary-writer"
  region                 = "ap-southeast"
  instance_type          = "g6-standard-1"
  backups_enabled        = false
  verify_operator        = true
  gateway_ssh_public_key = var.writer_operator_ssh_public_key
}

output "writer_hostname" {
  value = module.writer.hostname
}

output "writer_linode_id" {
  value = module.writer.linode_id
}

variable "writer_operator_ssh_public_key" {
  type        = string
  description = "An enrolled human operator's FIDO OpenSSH public key for this writer."

  validation {
    condition     = can(regex("^sk-ssh-ed25519@openssh\\.com [A-Za-z0-9+/]+={0,2}$", trimspace(var.writer_operator_ssh_public_key)))
    error_message = "Supply the enrolled operator's FIDO Ed25519 OpenSSH public key without its comment."
  }
}

variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "Encryption input for the writer host stack, kept outside the writer."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "Supply a separate state passphrase of at least 32 characters."
  }
}

variable "linode_token" {
  type        = string
  sensitive   = true
  description = "The gateway's scoped Linode token for this bootstrap stack."
}
