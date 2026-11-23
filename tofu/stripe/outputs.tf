# For tofu/console TF_VAR_checkout_price_ids: product name -> live price.
output "box_price_ids" {
  description = "catalogue/boxes.json product name -> Stripe live price ID."
  value       = { for sku, p in stripe_price.box : sku => try(stripe_price.locked[sku].id, p.id) }
}

# The yearly prices (product name -> live price ID). The console does not
# sell them yet: annual checkout is its own change.
output "annual_price_ids" {
  description = "catalogue/boxes.json product name -> Stripe live yearly price ID."
  value       = { for sku, p in stripe_price.annual : sku => p.id }
}

# For the console CREDIT_PACKS binding (ui/worker/credits.ts).
output "credit_packs" {
  description = "CREDIT_PACKS: [{sku, label, price_id, price_cents, commit_cents}], commit = price / 1.1 rounded."
  value = [for sku in sort(keys(local.packs)) : {
    sku          = sku
    label        = local.packs[sku].label
    price_id     = stripe_price.pack[sku].id
    price_cents  = local.packs[sku].price_cents
    commit_cents = floor(local.packs[sku].price_cents / 1.1 + 0.5)
  }]
}

# Register row stripe-live-webhook-secret. Never printed.
output "webhook_secret" {
  description = "The live webhook endpoint's signing secret (tofu/console TF_VAR_stripe_webhook_secret)."
  sensitive   = true
  value       = stripe_webhook_endpoint.console.secret
}

# For tofu/console TF_VAR_checkout_coupons (the CHECKOUT_COUPONS binding):
# the coupon a grant of each promotion applies, and the products it covers.
output "promotion_coupons" {
  description = "catalogue/promotions.json name -> {coupon, products}."
  value = { for k, c in stripe_coupon.promo : k => {
    coupon   = c.id
    products = local.promos[k].products
  } }
}

# For tofu/console TF_VAR_gst_tax_rates (the GST_TAX_RATES binding).
output "gst_tax_rates" {
  description = "The GST 10% tax rate IDs: {exclusive (box prices), inclusive (credit packs)}."
  value       = var.tax_and_portal ? { for k, r in stripe_tax_rate.gst : k => r.id } : null
}

# For tofu/console TF_VAR_portal_configuration (the PORTAL_CONFIGURATION
# binding, ui/worker/routes/billing.ts).
output "portal_configuration_id" {
  description = "The customer portal configuration: card, invoices and cancel with a reason step."
  value       = one(stripe_billing_portal_configuration.console[*].id)
}
