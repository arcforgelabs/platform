variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "linode_token" {
  type        = string
  sensitive   = true
  description = "Linode API token. platform-tofu sets it from plan/ or apply/customers.env on the gateway."
}

variable "tailscale_oauth_client" {
  type        = string
  sensitive   = true
  description = "Tailscale OAuth client secret (tskey-client-...). platform-tofu sets it from plan/ or apply/customers.env on the gateway."
}

variable "gateway_ssh_public_key" {
  type        = string
  description = "The public half of the gateway's customers-deploy key, the only SSH key on each customer host. Not secret; the gateway-runner role writes TF_VAR_gateway_ssh_public_key into the stack's env files."
}

variable "customers_dir" {
  type        = string
  description = "Folder of customer files, one <client id>.yaml each."
  default     = "../../customers"
}

variable "account_id" {
  type        = string
  description = "Cloudflare account (the same account as the state buckets)."
  default     = "fdc03af65091401927c0557d895df743"
}

variable "zone_name" {
  type        = string
  description = "The customer-only domain."
  default     = "arcforge.space"
}

variable "team_name" {
  type        = string
  description = "The Zero Trust team name."
  default     = "steep-queen-0096"
}
