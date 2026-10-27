variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/staff-keycloak-host.sops.yaml. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "label" {
  type        = string
  description = "Vultr label and tailnet host name. The WebAuthn relying party ID is <label>.<tailnet_domain>, and registered YubiKeys are bound to it: never change it."
  default     = "prod-staff-keycloak"

  validation {
    condition     = var.label == "prod-staff-keycloak"
    error_message = "The label is part of the relying party ID. Changing it orphans every registered YubiKey."
  }
}

variable "tailnet_domain" {
  type        = string
  description = "MagicDNS suffix of the arcforge.au tailnet."
  default     = "tail652898.ts.net"
}

variable "region" {
  type        = string
  description = "Vultr Sydney."
  default     = "syd"
}

variable "plan" {
  type        = string
  description = "Vultr Regular Cloud Compute, 1 vCPU, 2 GB, US$10 a month (26 Oct 2026)."
  default     = "vc2-1c-2gb"
}

variable "os_id" {
  type        = number
  description = "Ubuntu 26.04 LTS x64 (Vultr /v2/os, read 26 Oct 2026). Latest LTS, per the latest-Ubuntu rule."
  default     = 2760
}

variable "tailscale_version" {
  type        = string
  description = "Tailscale package installed at first boot."
  default     = "1.104.1"
}

variable "keycloak_image" {
  type        = string
  description = "Keycloak 26.8.1, pinned by digest (quay.io tag 26.8.1-0, 13 Oct 2026). Renovate waits 7 days after a release."
  default     = "quay.io/keycloak/keycloak@sha256:79c623a22abacf3fe6c00a5fb30f5b7843d717b234033b80995891c06116d244"
}

variable "gateway_ssh_public_key" {
  type        = string
  description = "prod-forge-gateway's deploy key for this host (public). sshd accepts it on the tailnet only, and only until gateway_ssh_window_hours after the plan."
}

variable "gateway_ssh_window_hours" {
  type        = number
  description = "Hours after the plan that sshd accepts prod-forge-gateway's key (OpenSSH expiry-time). After that, the only way in is the Vultr console (Samuel, 26 Oct 2026)."
  default     = 2

  validation {
    condition     = var.gateway_ssh_window_hours >= 1 && var.gateway_ssh_window_hours <= 6
    error_message = "The SSH window is 1 to 6 hours."
  }
}
