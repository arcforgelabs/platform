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
  description = "A restricted Stripe sandbox key (rk_test_). From the stack's env file; never typed."
  default     = ""

  # Sandbox only. Live mode is its own state key, keys and Deploy record
  # (platform#815), after Samuel locks the prices.
  validation {
    condition     = var.stripe_api_key == "" || startswith(var.stripe_api_key, "rk_test_")
    error_message = "Only a restricted sandbox key (rk_test_) is accepted."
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
