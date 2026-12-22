# The console checkout (ui/worker/checkout.ts, ui/docs/checkout-test-mode.md). Off until checkout_open is true; then all or none.
#
#   /buy, /buy/status    the buy pages (the SPA shell and its static files)
#   /checkout/*          order, status and Stripe session routes
#   /webhooks/stripe     Stripe's signed events
#
# These paths get their own Access app with a bypass policy, more specific
# than the console app, so a buyer with no Arc Forge sign-in can reach them.
# Every /api/* route keeps the console app. The Worker guards the public
# routes itself: exact Origin, Turnstile, the native rate limiter and the
# Stripe signature. The Stripe key's prefix sets the mode: rk_test_ is the
# sandbox, rk_live_ is live. Live (Samuel, 13 Nov 2026: go-live drips in):
# a locked price is on sale to every account; a draft price sells only to an
# account with a staff grant (D1 account_grants), whose coupon the Worker
# puts on the session itself. No person types a code.
#
# Needs order_db_bound (the D1 order database) and, on the apply key,
# Turnstile Sites Write (README, Credentials). The Stripe values come from
# the apply env: a restricted key and the webhook endpoint's signing secret
# (tofu/stripe).

# One reviewed order. The runner independently requires the same order ID,
# account and a verified candidate. No order or test keys on ordinary installs.
variable "sandbox_order" {
  type    = object({ account = string, buyer = string, order = string, price = string })
  default = null
  validation {
    condition = var.sandbox_order == null ? true : (
      contains(jsondecode(file("../../catalogue/test-accounts.json")), var.sandbox_order.account) &&
      can(regex("^[a-f0-9]{64}$", var.sandbox_order.buyer)) &&
      can(regex("^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$", var.sandbox_order.order)) &&
      can(regex("^price_[a-zA-Z0-9]+$", var.sandbox_order.price))
    )
    error_message = "Use an approved account, owner email SHA256, new order UUIDv4 and sandbox price ID."
  }
}

variable "sandbox_checkout_key" {
  type      = string
  sensitive = true
  default   = ""
  validation {
    condition     = var.sandbox_checkout_key == "" || can(regex("^rk_test_[A-Za-z0-9]{20,200}$", var.sandbox_checkout_key))
    error_message = "Sandbox Checkout requires a restricted test key."
  }
}

variable "sandbox_webhook_secret" {
  type      = string
  sensitive = true
  default   = ""
  validation {
    condition     = var.sandbox_webhook_secret == "" || can(regex("^whsec_[A-Za-z0-9]{20,200}$", var.sandbox_webhook_secret))
    error_message = "Use the signing secret of the hosted sandbox endpoint."
  }
}

variable "checkout_open" {
  type        = bool
  description = "Open the console checkout: bindings, Turnstile, rate limiter and the public paths."
  # true since Deploy #1294 (#1166 step 12). The price IDs, coupons and the
  # webhook secret come from the env files (platform-console stripe-values).
  default = true

  # The Stripe values are in the apply env only (a plan key holds no write
  # key), so a hand plan cannot check them: without them the Worker's
  # checkout answers 503 (fail closed), never a live charge.
  validation {
    condition     = !var.checkout_open || (var.order_db_bound && length(var.checkout_price_ids) > 0)
    error_message = "checkout_open needs order_db_bound and at least one price in checkout_price_ids."
  }
}

# Product name (catalogue/boxes.json key, the checkout sku) to its Stripe
# price. Each price has lookup_key = the product name (catalogue/README.md).
variable "checkout_price_ids" {
  type        = map(string)
  description = "catalogue/boxes.json product name -> Stripe price ID (in the key's mode). Only these products are on sale."
  default     = {}

  validation {
    condition     = alltrue([for sku, id in var.checkout_price_ids : can(regex("^price_[a-zA-Z0-9]+$", id))])
    error_message = "Give Stripe price IDs: price_ and letters or digits."
  }
}

variable "catalogue_file" {
  type        = string
  description = "The box catalogue (labels of the products on sale)."
  default     = "../../catalogue/boxes.json"
}

# tofu/stripe output promotion_coupons, placed by platform-console
# stripe-values: the coupon a grant of each promotion applies.
variable "checkout_coupons" {
  type = map(object({
    coupon   = string
    products = list(string)
  }))
  description = "catalogue/promotions.json name -> {Stripe coupon ID, the products it covers}."
  default     = {}

  validation {
    condition = alltrue([for name, c in var.checkout_coupons :
      can(regex("^[a-z][a-z0-9-]{0,39}$", name)) && can(regex("^[A-Za-z0-9_-]{1,64}$", c.coupon)) && length(c.products) > 0
    ])
    error_message = "Each coupon needs a promotion name, a Stripe coupon ID and at least one product."
  }
}

# tofu/stripe output gst_tax_rates, placed by platform-console
# stripe-values: GST 10% on each Checkout line. Null until placed; the
# Worker then refuses a live sale that takes money (only a coupon 100% off
# forever still sells).
variable "gst_tax_rates" {
  type = object({
    exclusive = string
    inclusive = string
  })
  description = "The GST tax rate IDs: {exclusive (box prices), inclusive (credit packs)}."
  default     = null

  validation {
    condition     = var.gst_tax_rates == null || alltrue([for id in values(var.gst_tax_rates) : can(regex("^txr_[A-Za-z0-9]{1,64}$", id))])
    error_message = "Each GST tax rate is a Stripe tax rate ID (txr_...)."
  }
}

# tofu/stripe output portal_configuration_id, placed by platform-console
# stripe-values: the customer portal (card, invoices, cancel with a reason)
# that the Billing page opens (ui/worker/routes/billing.ts). Null until
# placed; the Worker then answers that billing is not connected.
variable "portal_configuration" {
  type        = string
  description = "The Stripe customer portal configuration ID (bpc_...)."
  default     = null

  validation {
    condition     = var.portal_configuration == null || can(regex("^bpc_[A-Za-z0-9]{1,64}$", var.portal_configuration))
    error_message = "The portal configuration is a Stripe portal configuration ID (bpc_...)."
  }
}

# Stripe Tax decides GST from the buyer's billing address (Samuel, 16 Nov
# 2026: GST only for buyers in Australia). The Worker then sells live only
# while the Stripe account holds an active tax registration for Australia
# (the checkout key reads it: Tax registrations Read), and the fixed
# gst_tax_rates are no longer used on new sessions. false: the fixed rate on
# every line, wherever the buyer is.
variable "stripe_tax" {
  type        = bool
  description = "Let Stripe Tax decide GST from the billing address (STRIPE_TAX = automatic)."
  default     = true
}

variable "stripe_secret_key" {
  type        = string
  sensitive   = true
  description = "A restricted Stripe key: rk_live_ (live) or rk_test_ (sandbox). From the apply env; never typed."
  default     = ""

  validation {
    condition     = var.stripe_secret_key == "" || startswith(var.stripe_secret_key, "rk_live_") || startswith(var.stripe_secret_key, "rk_test_")
    error_message = "Only a restricted Stripe key (rk_live_ or rk_test_) is accepted."
  }
}

variable "stripe_webhook_secret" {
  type        = string
  sensitive   = true
  description = "The signing secret of the webhook endpoint for /webhooks/stripe (tofu/stripe). From the apply env."
  default     = ""

  validation {
    condition     = var.stripe_webhook_secret == "" || startswith(var.stripe_webhook_secret, "whsec_")
    error_message = "Give the endpoint's signing secret (whsec_)."
  }
}

locals {
  checkout  = var.checkout_open ? 1 : 0
  catalogue = jsondecode(file(var.catalogue_file))
  # The plan card's sub line (catalogue/plan-copy.json, beside boxes.json).
  plan_copy = jsondecode(file("${dirname(var.catalogue_file)}/plan-copy.json"))
  checkout_catalogue = [for sku in sort(keys(var.checkout_price_ids)) : {
    sku         = sku
    label       = try(local.catalogue[sku].label, null)
    price_id    = var.checkout_price_ids[sku]
    price_state = try(local.catalogue[sku].price_state, "draft")
    # Shown on the console plan list (A$ a month, ex GST). The Worker refuses
    # an order when the Stripe price differs, so the shown price is the paid one.
    price_aud_month         = try(local.catalogue[sku].draft_price_aud_month, null)
    router_budget_aud_month = try(local.catalogue[sku].router_budget_aud_month, null)
    summary                 = try(local.plan_copy[sku].summary, null)
  }]
  # The SPA shell the buy pages load, plus the Worker's public routes.
  checkout_public_paths = ["buy", "checkout", "webhooks/stripe", "assets", "fonts", "themes", "theme-boot.js", "favicon.svg", "manifest.webmanifest"]
  # main.tf runs every document through the Worker: an SPA can enter
  # embedded payment from any authenticated shell. No Access bypass is added.
}

resource "terraform_data" "catalogue_check" {
  count = local.checkout
  lifecycle {
    precondition {
      condition     = alltrue([for sku in keys(var.checkout_price_ids) : try(local.catalogue[sku].label, "") != ""])
      error_message = "Every checkout_price_ids key must be a product with a label in catalogue/boxes.json."
    }
  }
}

resource "cloudflare_turnstile_widget" "checkout" {
  count = local.checkout

  account_id = var.account_id
  name       = "Platform console checkout"
  domains    = [var.hostname]
  mode       = "managed"
  region     = "world"
}

resource "cloudflare_zero_trust_access_policy" "checkout_public" {
  count = local.checkout

  account_id = var.account_id
  name       = "Platform console checkout: public, guarded by the Worker"
  decision   = "bypass"
  include    = [{ everyone = {} }]
}

resource "cloudflare_zero_trust_access_application" "checkout_public" {
  count = local.checkout

  account_id = var.account_id
  type       = "self_hosted"
  name       = "Platform console checkout (public)"
  domain     = "${var.hostname}/buy"
  destinations = [for p in local.checkout_public_paths : {
    type = "public"
    uri  = "${var.hostname}/${p}"
  }]

  app_launcher_visible = false

  policies = [
    { id = cloudflare_zero_trust_access_policy.checkout_public[0].id, precedence = 1 },
  ]
}

locals {
  # A for over a tuple: the objects differ in shape, so no conditional. Each
  # condition is non-sensitive, so the plan still shows every other binding.
  checkout_bindings = [for b in [
    { type = "ratelimit", name = "CHECKOUT_LIMITER", namespace_id = "1078", simple = { limit = 10, period = 60 } },
    { type = "plain_text", name = "CHECKOUT_ORIGIN", text = "https://${var.hostname}" },
    { type = "plain_text", name = "CHECKOUT_CATALOGUE", text = jsonencode(local.checkout_catalogue) },
    { type = "plain_text", name = "STRIPE_PUBLISHABLE_KEY", text = var.stripe_publishable_key, set = var.stripe_publishable_key != "" },
    { type = "plain_text", name = "CHECKOUT_COUPONS", text = jsonencode(var.checkout_coupons) },
    { type = "plain_text", name = "GST_TAX_RATES", text = jsonencode(var.gst_tax_rates), set = var.gst_tax_rates != null },
    { type = "plain_text", name = "STRIPE_TAX", text = "automatic", set = var.stripe_tax },
    { type = "plain_text", name = "PORTAL_CONFIGURATION", text = coalesce(var.portal_configuration, "unset"), set = var.portal_configuration != null },
    { type = "plain_text", name = "TURNSTILE_SITE_KEY", text = one(cloudflare_turnstile_widget.checkout[*].sitekey) },
    { type = "secret_text", name = "TURNSTILE_SECRET_KEY", text = one(cloudflare_turnstile_widget.checkout[*].secret) },
    { type = "plain_text", name = "SANDBOX_ORDER", text = jsonencode(var.sandbox_order), set = var.sandbox_order != null },
    { type = "secret_text", name = "SANDBOX_CHECKOUT_KEY", text = var.sandbox_checkout_key, set = var.sandbox_order != null && nonsensitive(var.sandbox_checkout_key != "") },
    { type = "secret_text", name = "SANDBOX_WEBHOOK_SECRET", text = var.sandbox_webhook_secret, set = var.sandbox_order != null && nonsensitive(var.sandbox_webhook_secret != "") },
    { type = "secret_text", name = "STRIPE_SECRET_KEY", text = var.stripe_secret_key, set = nonsensitive(var.stripe_secret_key != "") },
    { type = "secret_text", name = "STRIPE_WEBHOOK_SECRET", text = var.stripe_webhook_secret, set = nonsensitive(var.stripe_webhook_secret != "") },
    # An empty Stripe value (a hand plan: the values are in the apply env
    # only) gives no binding, never an empty one.
  ] : { for k, v in b : k => v if k != "set" } if var.checkout_open && try(b.set, true)]
}

# Public, non-secret Stripe.js key. An empty or wrong-mode key fails closed
# in the Worker; activation must verify that it belongs to the same account.
variable "stripe_publishable_key" {
  type = string
  # The live publishable key of the Arc Forge Stripe account
  # (acct_14bXQqG07jWG2NIf), read in its Dashboard next to the restricted key
  # platform console checkout (Deploy #1294 part B, 15 Nov 2026). Not secret:
  # Stripe.js sends it from every buyer's browser.
  default     = "pk_live_514bXQqG07jWG2NIf3Y2OgvXnvOqRunnLdN9tjwShyDTdexmFfX9yKjpD998NF70hipjvOm5mbx1TbpSQcpbj127K00v3rGHUtk"
  description = "Stripe publishable key for embedded claw checkout; same account/mode as the restricted server key."
  validation {
    condition     = var.stripe_publishable_key == "" || can(regex("^pk_(test|live)_[A-Za-z0-9]+$", var.stripe_publishable_key))
    error_message = "Use an empty value or a Stripe pk_test_/pk_live_ publishable key."
  }
}
