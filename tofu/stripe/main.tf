# Stripe products, prices and the webhook endpoint, from catalogue/.
# Draft prices (Samuel, 12 Nov 2026: build with draft prices, lock them
# last). A Stripe price amount cannot change in place: a new amount is a new
# price. The gateway's bounded apply admits only creates and updates (no
# replace, no delete), so a price lock is one create and one update: the
# locked price is a new object (stripe_price.locked) that takes the lookup
# key, and the old draft price stays at its address, archived in place
# (active = false) at its old amount (local.archived_box_prices).

locals {
  boxes  = jsondecode(file("${var.catalogue_dir}/boxes.json"))
  packs  = jsondecode(file("${var.catalogue_dir}/credit-packs.json"))
  promos = jsondecode(file("${var.catalogue_dir}/promotions.json"))

  # The plan card's sub line, customer-facing copy only. It is not in
  # boxes.json, because the order runner admits no other field there.
  plan_copy = jsondecode(file("${var.catalogue_dir}/plan-copy.json"))

  # The draft amount (A$ a month) of each box whose draft price was
  # replaced by a locked one. Its old price keeps this amount and is
  # archived in place; stripe_price.locked sells the catalogue amount.
  # Samuel locked the team server on 16 November 2026 (A$11,465 draft).
  archived_box_prices = {
    team-server = 11465
  }
  # A box locked after a draft sale gets its locked price as a second
  # object. A box locked from its first price (Team, 23 November 2026) has
  # one price only, stripe_price.box, which holds the lookup key.
  locked_boxes = { for sku, b in local.boxes : sku => b if b.price_state == "locked" && contains(keys(local.archived_box_prices), sku) }

  # The yearly price of each box sold by the year (Samuel, 23 November
  # 2026: 2 months free). A$ a year, ex GST: Team 10 x A$451.818 = A$4,518.18,
  # which is A$4,970 with GST. Kept here, not in boxes.json, because the
  # order runner admits no other field there.
  annual_box_prices = {
    team = 4518.18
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
  description = local.plan_copy[each.key].summary
  metadata    = { sku = each.key, catalogue = "boxes" }
}

# Monthly, per server, ex GST. The runner checks lookup_key == sku.
# A box in archived_box_prices keeps its old amount here, archived: no new
# sale uses it, and a subscription that holds it keeps working. Its lookup
# key moved to the locked price (null here: Stripe's value is kept).
# floor(x * 100 + 0.5): A$ to cents, rounded, as 586.36 * 100 is not a
# whole number in binary.
resource "stripe_price" "box" {
  for_each = local.boxes

  product             = stripe_product.box[each.key].id
  currency            = "aud"
  unit_amount         = floor(lookup(local.archived_box_prices, each.key, each.value.draft_price_aud_month) * 100 + 0.5)
  tax_behavior        = "exclusive"
  active              = !contains(keys(local.archived_box_prices), each.key)
  lookup_key          = contains(keys(local.archived_box_prices), each.key) ? null : each.key
  transfer_lookup_key = !contains(keys(local.archived_box_prices), each.key)
  nickname            = contains(keys(local.archived_box_prices), each.key) ? "${each.value.label}, monthly (archived draft)" : "${each.value.label}, monthly (${each.value.price_state})"
  metadata            = { sku = each.key, price_state = contains(keys(local.archived_box_prices), each.key) ? "archived" : each.value.price_state }

  recurring {
    interval = "month"
  }

  lifecycle {
    create_before_destroy = true
  }
}

# The locked price of each box Samuel locked: a new price that takes the
# lookup key from the archived draft price.
resource "stripe_price" "locked" {
  for_each = local.locked_boxes

  product             = stripe_product.box[each.key].id
  currency            = "aud"
  unit_amount         = floor(each.value.draft_price_aud_month * 100 + 0.5)
  tax_behavior        = "exclusive"
  lookup_key          = each.key
  transfer_lookup_key = true
  nickname            = "${each.value.label}, monthly (locked)"
  metadata            = { sku = each.key, price_state = "locked" }

  recurring {
    interval = "month"
  }

  lifecycle {
    precondition {
      condition     = contains(keys(local.archived_box_prices), each.key)
      error_message = "A locked box needs its old draft amount in archived_box_prices, so that the lock is one create and one update."
    }
  }
}

# The yearly price of a box in annual_box_prices. Its metadata sku is the
# product name, so the order runner builds the same box for it; its lookup
# key is "<sku>-annual", so the monthly price keeps the plain lookup key.
resource "stripe_price" "annual" {
  for_each = local.annual_box_prices

  product             = stripe_product.box[each.key].id
  currency            = "aud"
  unit_amount         = floor(each.value * 100 + 0.5)
  tax_behavior        = "exclusive"
  lookup_key          = "${each.key}-annual"
  transfer_lookup_key = true
  nickname            = "${local.boxes[each.key].label}, yearly (${local.boxes[each.key].price_state})"
  metadata            = { sku = each.key, price_state = local.boxes[each.key].price_state, interval = "year" }

  recurring {
    interval = "year"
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

# GST 10%, Australia. Box prices are ex GST, so their line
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

# The customer portal: card change, invoice history and
# cancel. Plan change stays off, so every resize goes through the console.
# A cancel takes effect at the end of the paid month (no refund in v0) and
# the customer can undo it until then. The portal asks why the customer
# leaves; the webhook saves the answer (ui/worker/cancel-feedback.ts, the
# same eight reasons). When the subscription ends, platform-billing-watch
# locks the box and the #819 keep time follows. A buyer may add the
# address and the tax ID (ABN) that a tax invoice shows.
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
    subscription_cancel = {
      enabled            = true
      mode               = "at_period_end"
      proration_behavior = "none"
      cancellation_reason = {
        enabled = true
        options = [
          "too_expensive",
          "missing_features",
          "switched_service",
          "unused",
          "too_complex",
          "customer_service",
          "low_quality",
          "other",
        ]
      }
    }
    subscription_update = { enabled = false }
  }
}
