variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/keycloak-host.sops.yaml. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "linode_token" {
  type        = string
  sensitive   = true
  description = "Linode API token. platform-tofu sets it from plan/ or apply/keycloak-host.env on the gateway."
}

variable "tailscale_oauth_client" {
  type        = string
  sensitive   = true
  description = "Tailscale OAuth client secret (tskey-client-...) with auth_keys for tag:keycloak. platform-tofu sets it from plan/ or apply/keycloak-host.env."
}

variable "gateway_ssh_public_key" {
  type        = string
  description = "The public half of the gateway's keycloak-deploy key, the only SSH key on the host. Not secret; the gateway-runner role writes TF_VAR_gateway_ssh_public_key into the stack's env files."
}

variable "account_id" {
  type        = string
  description = "Cloudflare account (the same account as the state buckets)."
  default     = "fdc03af65091401927c0557d895df743"
}

variable "zone_name" {
  type        = string
  description = "The zone that holds the sign-in address."
  default     = "arcforge.au"
}

variable "hostname" {
  type        = string
  description = "The public sign-in address: Keycloak's front-end URL and the OpenID issuer host."
  default     = "accounts.arcforge.au"

  validation {
    condition     = endswith(var.hostname, ".${var.zone_name}") && !startswith(var.hostname, "http")
    error_message = "Give a host name in the zone, with no https:// and no path."
  }
}

variable "label" {
  type        = string
  description = "Linode label, OS host name and tailnet machine name."
  default     = "prod-keycloak"

  validation {
    condition     = can(regex("^prod-keycloak(-drill)?$", var.label))
    error_message = "Only prod-keycloak, or prod-keycloak-drill for the restore drill."
  }
}

variable "region" {
  type        = string
  description = "Sydney: customer sign-in data stays in Australia."
  default     = "ap-southeast"
}

variable "production_peer_enabled" {
  type        = bool
  description = "Provision the second production host without installing Keycloak or enrolling a tunnel connector."
  default     = true
}

variable "instance_type" {
  type        = string
  description = "Linode 4GB, US$24 a month: Keycloak's base is about 1,250 MB plus PostgreSQL."
  default     = "g6-standard-2"
}

variable "image" {
  type        = string
  description = "Ubuntu 26.04 LTS, the latest LTS (Samuel's rule, 26 Oct 2026), with cloud-init for the Metadata service."
  default     = "linode/ubuntu26.04"
}

variable "tailscale_version" {
  type        = string
  description = "Tailscale package installed at first boot."
  default     = "1.104.4"
}
