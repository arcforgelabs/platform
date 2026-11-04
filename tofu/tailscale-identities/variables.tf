variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "Gateway-decrypted, per-stack SOPS passphrase; never a CLI argument."
  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "Use a state passphrase of at least 32 characters."
  }
}

variable "enable_box_clients" {
  type        = bool
  default     = false
  description = "First prove tailscale-logs; box clients are a later reviewed activation."
}

# Rotation is append-only. Keep prior generations until a separately named
# live delete, never an automatic replacement that revokes before delivery.
variable "generations" {
  type        = set(string)
  default     = ["initial"]
  description = "Retained OAuth generations. Add one for rotation; removal is a live delete."
  validation {
    condition     = length(var.generations) > 0 && alltrue([for g in var.generations : can(regex("^[a-z][a-z0-9-]{0,11}$", g))])
    error_message = "Retain at least one short, lowercase generation name."
  }
}

variable "active_generation" {
  type        = string
  default     = "initial"
  description = "Generation published into consumer KV paths; must remain in generations."
  validation {
    condition     = contains(var.generations, var.active_generation)
    error_message = "The published generation must be retained."
  }
}

variable "enable_github_plan_federation" {
  type        = bool
  default     = false
  description = "Source-only candidate. Hold off until trusted OIDC forwarding/exchange integration is separately reviewed; does not remove OAuth."
}

# Published only into this stack's plan object. Missing flag cannot turn the
# read client into a write client: requesting management scopes then fails.
variable "identity_plan" {
  type        = bool
  default     = false
  description = "The code-created management reader uses read-only access-token scopes."
}
