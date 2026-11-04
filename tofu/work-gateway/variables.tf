variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's state passphrase from secrets/tofu-state/work-gateway.sops.yaml. The gateway runner sets it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "label" {
  type        = string
  description = "The Haven successor's Vultr label and tailnet host name (platform#792). It runs beside prod-arc-haven until the cut-over."
  default     = "prod-arc-haven-02"

  validation {
    condition     = var.label == "prod-arc-haven-02"
    error_message = "This stack owns prod-arc-haven-02 only."
  }
}

variable "tailnet_tag" {
  type        = string
  description = "Haven's tailnet tag. The join key and first boot use it."
  default     = "tag:openclaw-gateway"

  validation {
    condition     = var.tailnet_tag == "tag:openclaw-gateway"
    error_message = "The Haven successor joins with Haven's tag only."
  }
}

variable "tailnet_domain" {
  type        = string
  description = "The Arc Forge tailnet name suffix."
  default     = "tail652898.ts.net"

  validation {
    condition     = can(regex("^[a-z0-9-]+\\.ts\\.net$", var.tailnet_domain))
    error_message = "Use a Tailscale domain, such as tail652898.ts.net."
  }
}

variable "region" {
  type        = string
  description = "Vultr Sydney."
  default     = "syd"
}

variable "plan" {
  type        = string
  description = "Bare metal: AMD EPYC 4245P, 6 cores and 12 threads, 32 GB, 2 x 960 GB NVMe, US$295 a month (Vultr /v2/plans-metal, 4 November 2026). NVMe in place of the SATA SSD plan vbm-6c-32gb, for SQLite write waits (platform#792)."
  default     = "vbm-6c-32gb-amd"
}

variable "os_id" {
  type        = number
  description = "Ubuntu 26.04 LTS x64. Vultr public /v2/os lists id 2760 (29 October and 4 November 2026)."
  default     = 2760
}

variable "tailscale_version" {
  type        = string
  description = "The Tailscale package version installed at first boot."
  default     = "1.104.4"

  validation {
    condition     = can(regex("^[0-9]+\\.[0-9]+\\.[0-9]+$", var.tailscale_version))
    error_message = "Use a Tailscale version such as 1.104.4."
  }
}

variable "gateway_ssh_public_key" {
  type        = string
  description = "The gateway deploy public key. Only arcforge accepts it, over the tailnet on port 2222."

  validation {
    condition     = can(regex("^ssh-ed25519 [A-Za-z0-9+/]+={0,2}( [^\\r\\n]+)?$", var.gateway_ssh_public_key))
    error_message = "Use one Ed25519 public key on one line."
  }
}
