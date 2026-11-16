# Stripe products, prices and the webhook endpoint, from catalogue/
# (platform#815, #1078). Sandbox only. Draft prices (Samuel, 12 Nov 2026:
# build with draft prices, lock them last): a changed amount is a new price
# that takes the lookup key; Stripe never deletes a price, so the old one is
# archived (active = false) when it leaves the state.

locals {
  boxes  = jsondecode(file("${var.catalogue_dir}/boxes.json"))
  packs  = jsondecode(file("${var.catalogue_dir}/credit-packs.json"))
  promos = jsondecode(file("${var.catalogue_dir}/promotions.json"))

  # Customer-facing copy only, not catalogue fields or price-release decisions.
  box_descriptions = {
    personal    = "Your own managed AI agent."
    team-server = "A dedicated AI agent server for your team."
  }

  # The events ui/worker/checkout.ts handles, and nothing else.
  webhook_events = [
    "checkout.session.completed",
    "checkout.session.async_payment_succeeded",
    "checkout.session.async_payment_failed",
    "invoice.paid",
    "invoice.payment_failed",
    "customer.subscription.updated",
    "customer.subscription.deleted",
  ]
}

resource "stripe_product" "box" {
  for_each = local.boxes

  name        = each.value.label
  description = local.box_descriptions[each.key]
  metadata    = { sku = each.key, catalogue = "boxes" }
}

# Monthly, per server, ex GST. The runner checks lookup_key == sku.
resource "stripe_price" "box" {
  for_each = local.boxes

  product             = stripe_product.box[each.key].id
  currency            = "aud"
  unit_amount         = each.value.draft_price_aud_month * 100
  tax_behavior        = "exclusive"
  lookup_key          = each.key
  transfer_lookup_key = true
  nickname            = "${each.value.label}, monthly (${each.value.price_state})"
  metadata            = { sku = each.key, price_state = each.value.price_state }

  recurring {
    interval = "month"
  }

  lifecycle {
    create_before_destroy = true
  }
}

resource "stripe_product" "credits" {
  name        = "Arc Forge credits"
  description = "Prepaid credit for Arc Forge usage."
  metadata    = { catalogue = "credit-packs" }
}

# One-time, GST inclusive. The commit (credits.ts) is the price ex GST.
resource "stripe_price" "pack" {
  for_each = local.packs

  product             = stripe_product.credits.id
  currency            = "aud"
  unit_amount         = each.value.price_cents
  tax_behavior        = "inclusive"
  lookup_key          = each.key
  transfer_lookup_key = true
  nickname            = "${each.value.label} (${each.value.price_state})"
  metadata            = { sku = each.key, price_state = each.value.price_state }

  lifecycle {
    create_before_destroy = true
  }
}

resource "stripe_webhook_endpoint" "console" {
  url            = "https://${var.console_hostname}/webhooks/stripe"
  enabled_events = local.webhook_events
  # The API version of the Worker's Stripe SDK (ui/pnpm-lock.yaml).
  api_version = "2026-10-28.endive"
  description = "Platform console checkout and credit top-ups (tofu/stripe)"
}

# The cost lever (Samuel, 12 and 13 Nov 2026): a waived or reduced box is a
# coupon, limited to named catalogue boxes and to a number of uses. Nobody
# types a code: staff give an account a grant in the console database
# (account_grants), and the checkout puts that promotion's coupon on the
# session (ui/worker/checkout.ts admit). The order runner accepts a free
# order only when Stripe shows this coupon, by its metadata. Live: a coupon
# here waives real money, so max_redemptions is the hard cap.
resource "stripe_coupon" "promo" {
  for_each = local.promos

  name            = each.value.label
  percent_off     = each.value.percent_off
  duration        = each.value.duration
  max_redemptions = each.value.max_redemptions
  metadata        = { promotion = each.key, catalogue = "promotions" }

  applies_to {
    products = [for sku in each.value.products : stripe_product.box[sku].id]
  }
}

# GST 10%, Australia (platform#815). Box prices are ex GST, so their line
# carries the exclusive rate; credit packs include GST, so theirs carries
# the inclusive rate and the total stays the pack price. The console puts
# the rate on each Checkout line (ui/worker/checkout.ts, credits.ts); a
# subscription keeps it on every later invoice. A tax rate can not change
# its percentage: a new rate is a new object.
resource "stripe_tax_rate" "gst" {
  for_each = var.tax_and_portal ? { exclusive = false, inclusive = true } : {}

  display_name = "GST"
  description  = "Australian GST 10%, ${each.key} (tofu/stripe)"
  percentage   = 10
  inclusive    = each.value
  country      = "AU"
  tax_type     = "gst"
  active       = true
  metadata     = { catalogue = "tax", behaviour = each.key }
}

# The customer portal (platform#815): card change and invoice history
# only. Cancel and plan change stay off, so every cancel and resize goes
# through the console. The console cancel step asks why the customer leaves
# and sends it as cancellation_details (ui/worker/cancel-feedback.ts), so
# the portal's own reason step is not needed. A buyer may add the address
# and the tax ID (ABN) that a tax invoice shows.
resource "stripe_billing_portal_configuration" "console" {
  count = var.tax_and_portal ? 1 : 0

  name               = "Platform console"
  default_return_url = "https://${var.console_hostname}/"

  features = {
    invoice_history       = { enabled = true }
    payment_method_update = { enabled = true }
    customer_update = {
      enabled         = true
      allowed_updates = ["address", "tax_id"]
    }
    subscription_cancel = { enabled = false }
    subscription_update = { enabled = false }
  }
}
