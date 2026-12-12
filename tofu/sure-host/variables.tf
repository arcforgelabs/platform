variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/sure-host.sops.yaml. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "sure_owner_email" {
  type        = string
  description = "The single Arc Forge account authorized for Sure, from the gateway stack inputs."

  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9._+-]*@[a-z0-9-]+([.][a-z0-9-]+)+$", var.sure_owner_email))
    error_message = "Set the single approved Arc Forge email address."
  }
}

variable "label" {
  type        = string
  description = "Vultr label and tailnet host name. The gateway reaches SSH at <label>.<tailnet_domain>."
  default     = "sure-1"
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
  description = "Vultr Regular Cloud Compute, 2 vCPU and 4 GB RAM."
  default     = "vc2-2c-4gb"
}

variable "os_id" {
  type        = number
  description = "Ubuntu 26.04 LTS x64 (Vultr /v2/os, scripts/policy/box-policy.py VULTR_LATEST). Sure runs in Docker, so the host release is ours to pick."
  default     = 2760
}

variable "tailscale_version" {
  type        = string
  description = "Tailscale package installed at first boot."
  default     = "1.104.4"
}

# Pin the image digests for reviewed deployments.
# pull request, never by "latest".
variable "sure_image" {
  type        = string
  description = "Sure personal finance."
  default     = "ghcr.io/we-promise/sure:2026.12.9@sha256:e0b7770bfcbeb6ea02a9508bd53b12ee20822c1c43111c7e73a204210ab99d67"

  validation {
    condition     = can(regex("^ghcr[.]io/we-promise/sure:[0-9.]+@sha256:[0-9a-f]{64}$", var.sure_image))
    error_message = "Pin a Sure release by its registry digest."
  }
}

variable "postgres_image" {
  type        = string
  description = "PostgreSQL 16, the major used by the pinned Sure release."
  default     = "postgres:16.14@sha256:95206741a5b214807675e14165369d05b93a9cf692223b616d07cca227e74b0b"

  validation {
    condition     = can(regex("@sha256:[0-9a-f]{64}$", var.postgres_image))
    error_message = "Pin the image by its digest."
  }
}

variable "redis_image" {
  type        = string
  description = "Redis for Sure's queues and live updates."
  default     = "redis:8.4.8-alpine@sha256:ff72f74e4f471df79ed920aa8bbc35efe72ff8a1f8acdc50aad5dbb9b14a4034"

  validation {
    condition     = can(regex("@sha256:[0-9a-f]{64}$", var.redis_image))
    error_message = "Pin the image by its digest."
  }
}

variable "hostname" {
  type        = string
  description = "Private finance hostname."
  default     = "money.arcforge.au"

  validation {
    condition     = endswith(var.hostname, ".${var.zone_name}") && !startswith(var.hostname, "http")
    error_message = "Give a host name in the zone, with no https:// and no path."
  }
}

variable "account_id" {
  type        = string
  description = "The Cloudflare account."
  default     = "fdc03af65091401927c0557d895df743"
}

variable "zone_name" {
  type        = string
  description = "The Cloudflare zone of the host name."
  default     = "arcforge.au"
}

variable "team_name" {
  type        = string
  description = "The Zero Trust team name; cloudflared checks Access tokens for this team."
  default     = "arcforgelabs"
}

variable "gateway_ssh_public_key" {
  type        = string
  description = "prod-forge-gateway's deploy key for this host (public). sshd accepts it on the tailnet only."
}
