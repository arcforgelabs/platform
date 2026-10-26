variable "state_passphrase_file" {
  type        = string
  description = "OpenTofu state encryption passphrase, inside the container."
  default     = "/creds/state-passphrase"
}

variable "linode_token_file" {
  type        = string
  description = "Linode API token, inside the container."
  default     = "/creds/linode-token"
}

variable "tailscale_oauth_file" {
  type        = string
  description = "Tailscale OAuth client secret with scope auth_keys for tag:openbao, inside the container."
  default     = "/creds/tailscale-oauth"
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

variable "gateway_ssh_public_key_file" {
  type        = string
  description = "prod-forge-gateway's deploy key for this host (public half), inside the container. sshd accepts it on the tailnet only."
  default     = "/creds/openbao-deploy.pub"
}

variable "tailscale_version" {
  type        = string
  description = "Tailscale package installed at first boot. Ansible holds it after that."
  default     = "1.104.1"
}
