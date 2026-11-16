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

# On: a live sale that takes money needs GST on its Checkout line
# (ui/worker/checkout.ts requireGst), so the price lock needs these rates.
# Before the apply, Arc adds Tax Rates and Customer portal to both restricted
# keys: read on the plan key, write on the apply key (register rows
# stripe-tofu-live-plan and stripe-tofu-live-apply). Off-switch: false, then
# one apply.
variable "tax_and_portal" {
  type        = bool
  description = "Make the GST tax rates and the customer portal configuration."
  default     = true
}
