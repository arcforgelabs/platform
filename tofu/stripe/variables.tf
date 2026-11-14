variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/stripe.sops.yaml. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "stripe_api_key" {
  type        = string
  sensitive   = true
  description = "A restricted live Stripe key (rk_live_). From the stack's env file; never typed."
  default     = ""

  # Live (Samuel, 13 Nov 2026: skip the sandbox; go-live drips in one
  # account at a time through staff grants, D1 account_grants). A sandbox, if
  # one comes back, is its own stack with its own state, never this one.
  validation {
    condition     = var.stripe_api_key == "" || startswith(var.stripe_api_key, "rk_live_")
    error_message = "Only a restricted live key (rk_live_) is accepted."
  }
}

variable "catalogue_dir" {
  type        = string
  description = "The catalogue folder (boxes.json, credit-packs.json)."
  default     = "../../catalogue"
}

variable "console_hostname" {
  type        = string
  description = "The console address whose /webhooks/stripe takes the events (tofu/console hostname)."
  default     = "platform.arcforge.au"
}

# Off until the restricted apply key has Tax Rates and Customer portal write
# (register row stripe-tofu-live-apply). Keys made before 14 Nov 2026 may
# lack them, and the first live order (platform#1166) must not wait on it.
# A one-line pull request turns it on, then one apply.
variable "tax_and_portal" {
  type        = bool
  description = "Make the GST tax rates and the customer portal configuration."
  default     = false
}
