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
  description = "Instance name and tailnet host name. The WebAuthn relying party ID is <label>.<tailnet_domain>, and registered YubiKeys are bound to it: never change it."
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

variable "google_access_token" {
  type        = string
  sensitive   = true
  description = "A one-hour OAuth access token for this project's builder (apply) or viewer (plan) service account, made by impersonation on workstation-01 (scripts/gcp/place-token). platform-tofu sets it; never type it."
}

variable "project" {
  type        = string
  description = "The Google Cloud project that holds only this box. identity@ is its only owner (scripts/gcp/staff-keycloak-project)."
  default     = "arcforge-staff-keycloak"
}

variable "region" {
  type        = string
  description = "Google Cloud Sydney."
  default     = "australia-southeast1"
}

variable "zone" {
  type        = string
  description = "One zone in Sydney. The disk lives here; snapshots stay in the region."
  default     = "australia-southeast1-b"
}

variable "machine_type" {
  type        = string
  description = "e2-small: 2 shared vCPU, 2 GB (Samuel, 27 Oct 2026)."
  default     = "e2-small"
}

variable "image" {
  type        = string
  description = "Ubuntu 26.04 LTS, the newest image of Canonical's family. Latest LTS, per the latest-Ubuntu rule. ignore_changes keeps a new image from replacing the host."
  default     = "ubuntu-os-cloud/ubuntu-2604-lts-amd64"
}

variable "tailscale_version" {
  type        = string
  description = "Tailscale package installed at first boot."
  default     = "1.104.4"
}

variable "keycloak_image" {
  type        = string
  description = "Keycloak 26.8.1, pinned by digest (quay.io tag 26.8.1-0, 13 Oct 2026), for first boot. The running host gets updates from staff_keycloak_image in ansible/roles/staff-keycloak (README, Version update): keep both the same."
  default     = "quay.io/keycloak/keycloak@sha256:79c623a22abacf3fe6c00a5fb30f5b7843d717b234033b80995891c06116d244"
}

variable "keycloak_theme_release" {
  type        = string
  description = "arcforgelabs/console release whose theme JAR (sign-in emails, platform#575) the host installs at first boot. The same release as ansible/roles/keycloak."
  default     = "v0.3.0"
}

variable "keycloak_theme_sha256" {
  type        = string
  description = "SHA-256 of that JAR, from the release's .sha256 file."
  default     = "c6fccfe491a3127dc8dac357593d8d57f05d3339bc4ecdce472e0143cf806380"

  validation {
    condition     = can(regex("^[0-9a-f]{64}$", var.keycloak_theme_sha256))
    error_message = "keycloak_theme_sha256 is 64 lowercase hex characters."
  }
}

variable "gateway_ssh_public_key" {
  type        = string
  description = "prod-forge-gateway's deploy key for this host (public). sshd accepts it on the tailnet only, and only until gateway_ssh_window_hours after the plan."
}

variable "gateway_ssh_window_hours" {
  type        = number
  description = "Hours after the plan that sshd accepts prod-forge-gateway's key (OpenSSH expiry-time). After that, the way in is the door (door.tf), which identity@ opens."
  default     = 2

  validation {
    condition     = var.gateway_ssh_window_hours >= 1 && var.gateway_ssh_window_hours <= 6
    error_message = "The SSH window is 1 to 6 hours."
  }
}
