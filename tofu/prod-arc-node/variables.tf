variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/prod-arc-node.sops.yaml. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "linode_token" {
  type        = string
  sensitive   = true
  description = "Linode API token. platform-tofu sets it from plan/ or apply/prod-arc-node.env on the gateway."
}

variable "tailscale_oauth_client" {
  type        = string
  sensitive   = true
  description = "Tailscale OAuth client secret (tskey-client-...). platform-tofu sets it from plan/ or apply/prod-arc-node.env on the gateway."
}

variable "label" {
  type        = string
  description = "Linode label, OS host name and tailnet machine name."
  default     = "prod-arc-node"

  validation {
    condition     = var.label == "prod-arc-node"
    error_message = "This stack builds prod-arc-node only."
  }
}

variable "region" {
  type        = string
  description = "Sydney."
  default     = "ap-southeast"
}

variable "instance_type" {
  type        = string
  description = "Linode 4GB (2 shared vCPU, 4 GB, 80 GB), US$24 a month. 2 GB is too small for Chromium plus the Node.js node host."
  default     = "g6-standard-2"
}

variable "image" {
  type        = string
  description = "Debian 13, with cloud-init for the Metadata service. Debian ships Chromium as a real package; Ubuntu ships it only as a snap."
  default     = "linode/debian13"
}

variable "tailscale_version" {
  type        = string
  description = "Tailscale package installed at first boot. The agent-node role holds it after that (versions.yaml, apt)."
  default     = "1.104.1"
}
