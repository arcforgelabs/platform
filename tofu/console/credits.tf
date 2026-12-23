# Prepaid credits (ui/worker/credits.ts, ui/docs/credits-sandbox.md): a
# top-up is paid in Stripe Checkout and held as a Metronome prepaid commit.
# Off until credits is true. Sandbox only: the Worker refuses any mode but
# "sandbox" and any Stripe key that is not a test key.
#
# Needs checkout_open (the D1 order database, the Stripe sandbox key and the
# webhook secret, and the public /webhooks/stripe path). The packs are draft
# prices until Samuel locks them; they come from tofu/stripe (output
# credit_packs). The Metronome values come from the apply env.

variable "credits" {
  type        = bool
  description = "Give the Worker the prepaid credits bindings (sandbox only)."
  default     = false

  validation {
    condition     = !var.credits || (var.checkout_open && length(var.credit_packs) > 0 && var.metronome_config != null)
    error_message = "credits needs checkout_open, at least one credit pack and metronome_config."
  }
}

# The credit packs on sale: one-time AUD Stripe test prices, GST included.
# commit_cents is the Metronome commit, the price less GST (A$50 -> 4545).
variable "credit_packs" {
  type = list(object({
    sku          = string
    label        = string
    price_id     = string
    price_cents  = number
    commit_cents = number
  }))
  description = "Credit packs (tofu/stripe output credit_packs): sku, label, Stripe test price, price with GST and commit without GST, in cents."
  default     = []

  validation {
    condition = alltrue([for p in var.credit_packs :
      can(regex("^[a-z0-9-]{1,32}$", p.sku)) && can(regex("^price_[a-zA-Z0-9]+$", p.price_id)) && p.label != "" &&
      p.price_cents > 0 && p.commit_cents > 0 && p.commit_cents < p.price_cents &&
      floor(p.price_cents) == p.price_cents && floor(p.commit_cents) == p.commit_cents
    ]) && length(distinct([for p in var.credit_packs : p.sku])) == length(var.credit_packs)
    error_message = "Each pack needs a unique lowercase sku, a label, a Stripe price ID and whole cents with commit_cents below price_cents."
  }
}

# platform-console metronome-values places all five; the AI use and plan AI
# allowance products are both there or both absent (no allowance credit).
variable "metronome_config" {
  type = object({
    rate_card_id         = string
    credit_product_id    = string
    credit_type_id       = string
    usage_product_id     = optional(string)
    ai_product_id        = optional(string)
    allowance_product_id = optional(string)
  })
  description = "The Metronome rate card, credit product, credit type (AUD), and either the shared usage product or the legacy AI use and plan allowance product IDs."
  default     = null

  validation {
    condition = var.metronome_config == null || (
      alltrue([for v in values(var.metronome_config) : v == null || can(regex("^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", v))]) &&
      (try(var.metronome_config.ai_product_id, null) == null) == (try(var.metronome_config.allowance_product_id, null) == null) &&
      (try(var.metronome_config.usage_product_id, null) == null || (
        try(var.metronome_config.ai_product_id, null) == null &&
        try(var.metronome_config.usage_product_id != var.metronome_config.credit_product_id, false)
      ))
    )
    error_message = "Give Metronome IDs as lowercase UUIDs, with a separate shared usage product or the legacy AI use and allowance pair."
  }
}

# "sandbox" (a test Stripe key and the Metronome sandbox) or "live" (a
# restricted live key, the GST tax rates and the Metronome live account,
# approved by Samuel 14 Nov 2026). The Worker refuses a mode that does not
# match its key.
variable "credits_mode" {
  type        = string
  description = "Credits mode: sandbox or live."
  default     = "sandbox"

  validation {
    condition     = contains(["sandbox", "live"], var.credits_mode)
    error_message = "Set credits_mode to sandbox or live."
  }
}

variable "metronome_api_key" {
  type        = string
  sensitive   = true
  description = "The console's Metronome API token (rows metronome-sandbox-console-key, metronome-live-console-key). From the apply env; never typed."
  default     = ""
}

locals {
  # An empty key (a hand plan: it is in the apply env only) gives no
  # binding, never an empty one. The Worker then answers 503.
  credit_bindings = [for b in [
    { type = "plain_text", name = "CREDITS_MODE", text = var.credits_mode },
    { type = "plain_text", name = "CREDIT_PACKS", text = jsonencode(var.credit_packs) },
    { type = "plain_text", name = "METRONOME_CONFIG", text = jsonencode(var.metronome_config == null ? null : { for k, v in var.metronome_config : k => v if v != null }) },
    { type = "secret_text", name = "METRONOME_API_KEY", text = var.metronome_api_key, set = nonsensitive(var.metronome_api_key != "") },
  ] : { for k, v in b : k => v if k != "set" } if var.credits && try(b.set, true)]
}
