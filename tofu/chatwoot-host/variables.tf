variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/chatwoot-host.sops.yaml. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "label" {
  type        = string
  description = "Vultr label and tailnet host name. The gateway reaches SSH at <label>.<tailnet_domain>."
  default     = "chatwoot-1"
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
  description = "Vultr Regular Cloud Compute, 2 vCPU, 4 GB, 80 GB SSD, about US$20 a month, plus about US$4 for daily backups (Samuel, 23 Nov 2026, decision card \"Approve the Chatwoot support box at about US$24 a month?\": \"Yes, build it\"). Chatwoot's own guide asks for 2 vCPU and 4 GB."
  default     = "vc2-2c-4gb"
}

variable "os_id" {
  type        = number
  description = "Ubuntu 26.04 LTS x64 (Vultr /v2/os, scripts/policy/box-policy.py VULTR_LATEST). Chatwoot runs in Docker, so the host release is ours to pick."
  default     = 2760
}

variable "tailscale_version" {
  type        = string
  description = "Tailscale package installed at first boot."
  default     = "1.104.4"
}

# Each image by tag and digest (Docker Hub, read 23 Nov 2026). Move them by
# pull request, never by "latest".
variable "chatwoot_image" {
  type        = string
  description = "Chatwoot Community edition (MIT, no Enterprise code)."
  default     = "chatwoot/chatwoot:v4.20.1-ce@sha256:5c88eb71134268cb702ae902bb399a239175c4dc24b3f0c6d6b3a2533a377e43"

  validation {
    condition     = can(regex("^chatwoot/chatwoot:v[0-9]+\\.[0-9]+\\.[0-9]+-ce@sha256:[0-9a-f]{64}$", var.chatwoot_image))
    error_message = "Pin a Community edition release (vX.Y.Z-ce) by its digest."
  }
}

variable "postgres_image" {
  type        = string
  description = "PostgreSQL 16 with pgvector, as Chatwoot's own compose file uses."
  default     = "pgvector/pgvector:0.8.7-pg16@sha256:484e838076e04939d27d3e176e91c86eea96236126023be8d3059761122e579f"

  validation {
    condition     = can(regex("@sha256:[0-9a-f]{64}$", var.postgres_image))
    error_message = "Pin the image by its digest."
  }
}

variable "redis_image" {
  type        = string
  description = "Redis for Chatwoot's queues and live updates."
  default     = "redis:8.4.8-alpine@sha256:ff72f74e4f471df79ed920aa8bbc35efe72ff8a1f8acdc50aad5dbb9b14a4034"

  validation {
    condition     = can(regex("@sha256:[0-9a-f]{64}$", var.redis_image))
    error_message = "Pin the image by its digest."
  }
}

variable "hostname" {
  type        = string
  description = "The staff address of Chatwoot. Cloudflare Access lets in only members of the Arc Forge account."
  default     = "support.arcforge.au"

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
  default     = "steep-queen-0096"
}

variable "staff_account" {
  type        = string
  description = "The Arc Forge account in Arc Forge sign-in (tofu/keycloak internal.tf local.internal_account_id). Its members are the Citadel staff: Owners are staff admins, the staff/support group is Support."
  default     = "c235hc"

  validation {
    condition     = can(regex("^c[0-9a-hjkmnp-tv-z]{5}$", var.staff_account))
    error_message = "Give an account id such as c235hc."
  }
}

variable "gateway_ssh_public_key" {
  type        = string
  description = "prod-forge-gateway's deploy key for this host (public). sshd accepts it on the tailnet only."
}
