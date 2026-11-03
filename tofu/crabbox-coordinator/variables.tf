variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/crabbox-coordinator.sops.yaml. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "account_id" {
  type        = string
  description = "Cloudflare account (the same account as the state buckets)."
  default     = "fdc03af65091401927c0557d895df743"
}

variable "team_name" {
  type        = string
  description = "The Zero Trust team name."
  default     = "steep-queen-0096"
}

variable "zone_name" {
  type        = string
  description = "The zone that holds the coordinator address."
  default     = "arcforge.au"
}

variable "hostname" {
  type        = string
  description = "The coordinator address (platform#504)."
  default     = "crabbox.arcforge.au"
}

variable "owner" {
  type        = string
  description = "The one Crabbox owner for every shared-token caller and for X Forge's serve agent. Serve places a lease only on a machine of the same owner."
  default     = "agents@arcforge.au"
}

variable "bundle_dir" {
  type        = string
  description = "The checked upstream coordinator build (bundle/, see RELEASE). Empty means no Worker (the tests use it)."
  default     = "bundle"
}

variable "serve_hostname" {
  type        = bool
  description = "Attach the Worker to the coordinator address. The Access app is made first (depends_on), so the address is never open."
  default     = true
}

variable "callers" {
  description = "Caller hosts. Each gets its own Access service token; output caller_access."
  type        = set(string)
  default     = ["haven", "x-forge-tests"]

  validation {
    condition     = alltrue([for c in var.callers : can(regex("^[a-z][a-z0-9-]{1,30}$", c))])
    error_message = "A caller name is lowercase letters, digits and dashes."
  }
}
