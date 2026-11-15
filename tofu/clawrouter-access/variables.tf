variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/clawrouter-access.sops.yaml. platform-tofu sets it; never type it."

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

variable "hostname" {
  type        = string
  description = "ClawRouter's address. The router Worker is hand-deployed by wrangler; this stack holds only its Access locks."
  default     = "clawrouter.arcforge.au"
}

variable "console_paths" {
  type        = list(string)
  description = "The paths of the one Access app, as the hand-built app had them (#1196): the upstream ClawRouter dashboard and admin paths."
  default     = ["/dashboard/*", "/v1/session*", "/v1/playground/*", "/v1/admin/*", "/v1/oauth/callback"]

  validation {
    condition     = length(var.console_paths) > 0 && alltrue([for p in var.console_paths : startswith(p, "/")])
    error_message = "Each path starts with /."
  }

  validation {
    condition     = length(setintersection(toset(var.console_paths), toset(["/", "/*", "/v1", "/v1/*", "/v1*"]))) == 0
    error_message = "Never put the whole host or all of /v1 behind this app: boxes call models there with their router key."
  }
}

variable "console_app_id" {
  type        = string
  description = "ID of the hand-built Access app \"ClawRouter Console\" that this stack adopts (#1196 plan, 14 Nov 2026)."
  default     = "5a041ac0-421f-42cb-9051-800d1ac097b8"
}

variable "adopt_console" {
  type        = bool
  description = "Import the hand-built app on the first apply. Only the tests set it to false (OpenTofu tests cannot import). After the first apply the import is a no-op."
  default     = true
}
