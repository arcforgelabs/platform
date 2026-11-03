variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/prod-forge-openbao.sops.yaml. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "linode_token" {
  type        = string
  sensitive   = true
  description = "Linode token that may write Linodes and firewalls. From apply/prod-forge-openbao.env (TF_VAR_linode_token); a plan gets a read-only one."
}

variable "label" {
  type        = string
  description = "Linode label and tailnet host name. The restore drill sets prod-forge-openbao-drill in its own workspace."
  default     = "prod-forge-openbao"

  validation {
    condition     = can(regex("^prod-forge-openbao(-drill)?$", var.label))
    error_message = "Only prod-forge-openbao, or prod-forge-openbao-drill for the restore drill."
  }
}

variable "region" {
  type        = string
  description = "Sydney."
  default     = "ap-southeast"
}

variable "instance_type" {
  type        = string
  description = "Linode 2GB, US$12 a month (business#85)."
  default     = "g6-standard-1"
}

variable "image" {
  type        = string
  description = "Ubuntu 26.04 LTS, with cloud-init for the Metadata service (Linode /v4/images, read 26 Oct 2026). Latest LTS, per the latest-Ubuntu rule."
  default     = "linode/ubuntu26.04"
}

variable "gateway_ssh_public_key" {
  type        = string
  description = "prod-forge-gateway's deploy key for this host (public half), from TF_VAR_gateway_ssh_public_key in apply/prod-forge-openbao.env. sshd accepts it on the tailnet only."

  validation {
    condition     = can(regex("^ssh-ed25519 [A-Za-z0-9+/=]+( .*)?$", var.gateway_ssh_public_key))
    error_message = "An ed25519 public key."
  }
}

variable "tailscale_version" {
  type        = string
  description = "Tailscale package installed at first boot. Ansible holds it after that."
  default     = "1.104.4"
}

variable "unseal_box" {
  type        = bool
  description = "Make the transit unseal box prod-forge-openbao-unseal (platform#675). Live cluster only; the drill workspace never makes one."
  default     = true
}

variable "unseal_instance_type" {
  type        = string
  description = "Nanode 1GB, US$5 a month: the unseal box holds one transit key."
  default     = "g6-nanode-1"
}
