# Stripe products, prices and the webhook endpoint, from catalogue/
# (platform#815, #1078). Sandbox only. Draft prices (Samuel, 12 Nov 2026:
# build with draft prices, lock them last): a changed amount is a new price
# that takes the lookup key; Stripe never deletes a price, so the old one is
# archived (active = false) when it leaves the state.

locals {
  boxes  = jsondecode(file("${var.catalogue_dir}/boxes.json"))
  packs  = jsondecode(file("${var.catalogue_dir}/credit-packs.json"))
  promos = jsondecode(file("${var.catalogue_dir}/promotions.json"))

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

  name     = each.value.label
  metadata = { sku = each.key, catalogue = "boxes" }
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
  name     = "Arc Forge credits"
  metadata = { catalogue = "credit-packs" }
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

# The cost lever (checkout.ts allow_promotion_codes): a waived or reduced box
# is a coupon behind a promotion code, limited to named catalogue boxes.
# Sandbox only, so a code here waives nothing that costs money: a test-mode
# payment is free. Live codes get their own stack with the live prices.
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

resource "stripe_promotion_code" "promo" {
  for_each = local.promos

  code            = each.value.code
  max_redemptions = each.value.max_redemptions
  metadata        = { promotion = each.key }

  promotion {
    type   = "coupon"
    coupon = stripe_coupon.promo[each.key].id
  }
}
