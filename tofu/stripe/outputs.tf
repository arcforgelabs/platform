# For tofu/console TF_VAR_checkout_price_ids: product name -> test price.
output "box_price_ids" {
  description = "catalogue/boxes.json product name -> Stripe sandbox price ID."
  value       = { for sku, p in stripe_price.box : sku => p.id }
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

# Register row stripe-sandbox-webhook-secret. Never printed.
output "webhook_secret" {
  description = "The sandbox webhook endpoint's signing secret (tofu/console TF_VAR_stripe_test_webhook_secret)."
  sensitive   = true
  value       = stripe_webhook_endpoint.console.secret
}

# Sandbox promotion codes the checkout takes (catalogue/promotions.json).
output "promotion_codes" {
  description = "catalogue/promotions.json name -> {code, coupon ID, promotion code ID} (sandbox)."
  value = { for k, p in stripe_promotion_code.promo : k => {
    code              = p.code
    coupon_id         = stripe_coupon.promo[k].id
    promotion_code_id = p.id
  } }
}
