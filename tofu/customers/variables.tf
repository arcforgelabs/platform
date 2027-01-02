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

variable "runner_canary_access" {
  type        = object({ account = string, slot = string })
  default     = null
  description = "The exact internal account and slot admitted to use its own canary SSH service token."
}

variable "vultr_api_key" {
  type        = string
  sensitive   = true
  default     = "unset"
  description = "Vultr key for team servers (modules/team-server and modules/team-cloud), as TF_VAR_vultr_api_key. The provider refuses an empty key even when the plan holds no Vultr resource, so the default is a placeholder that is not a key: a plan with no team server calls no Vultr API and needs nothing placed. The key placement for this stack comes with the first team server order."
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

variable "samuel_email" {
  type        = string
  sensitive   = true
  default     = null
  description = "Protected sign-in for the Arc restore rehearsal. Only its own workspace uses this input."
  validation {
    condition     = var.samuel_email == null || can(regex("^[a-z0-9._+-]+@[a-z0-9.-]+$", var.samuel_email))
    error_message = "The rehearsal support sign-in must be a lowercase email address."
  }
}

variable "customers_dir" {
  type        = string
  description = "Folder of customer files, one <client id>.yaml each."
  default     = "../../customers"
}

variable "shared_state_boxes" {
  type        = set(string)
  description = "The boxes built before each box had its own state. They stay in the shared state (the default workspace). Every other box has its own state, box-<box id>. Never add a box here; a box leaves this list when it is built again in its own state."
  default     = ["c0test"]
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

variable "c0test_retirement" {
  type        = bool
  default     = false
  description = "The fixed c0test retirement owner keeps existing shared support access and WARP labels. Normal plans retain their existing policy."
}

variable "team_name" {
  type        = string
  description = "The Zero Trust team name."
  default     = "arcforgelabs"
}

variable "direct_admin_boot" {
  description = "One reviewed team-cloud first boot. Infrastructure SSH CA public key only, without a comment."
  type = object({
    host = string
    ca   = string
  })
  default = null
}
