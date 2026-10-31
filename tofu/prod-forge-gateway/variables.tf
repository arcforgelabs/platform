variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/prod-forge-gateway.sops.yaml. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "linode_token" {
  type        = string
  sensitive   = true
  description = "Linode token that may write Linodes and firewalls. From apply/prod-forge-gateway.env (TF_VAR_linode_token); a plan gets a read-only one."
}

variable "label" {
  type        = string
  description = "Linode label. Linode labels are unique, so the host was built as prod-forge-gateway-next beside the old one and renamed after the old one was destroyed (README.md, Swap). The gateway-runner role sets the matching host and tailnet name."
  default     = "prod-forge-gateway"

  validation {
    condition     = can(regex("^prod-forge-gateway(-next)?$", var.label))
    error_message = "Only prod-forge-gateway-next, or prod-forge-gateway after the old host is gone."
  }
}

variable "region" {
  type        = string
  description = "Sydney."
  default     = "ap-southeast"
}

variable "instance_type" {
  type        = string
  description = "Linode 4GB (g6-standard-2), US$24 a month, the same size as the old host. OpenTofu plans for every stack run here."
  default     = "g6-standard-2"
}

variable "image" {
  type        = string
  description = "Ubuntu 26.04 LTS, with cloud-init for the Metadata service. Latest LTS, per the latest-Ubuntu rule."
  default     = "linode/ubuntu26.04"
}

variable "tailscale_version" {
  type        = string
  description = "Tailscale package installed at first boot. Ansible holds it after that."
  default     = "1.104.4"
}

variable "gateway_ssh_public_key" {
  type        = string
  description = "The old gateway's deploy key for a new host (public half), from TF_VAR_gateway_ssh_public_key. Used only when the host is built: authorized_keys and user data are ignored after that. Empty for the built host: the old gateway is deleted (platform#292) and root SSH login is closed (platform#339)."
  default     = ""

  validation {
    condition     = var.gateway_ssh_public_key == "" || can(regex("^ssh-ed25519 [A-Za-z0-9+/=]+( .*)?$", var.gateway_ssh_public_key))
    error_message = "An ed25519 public key, or empty."
  }
}
