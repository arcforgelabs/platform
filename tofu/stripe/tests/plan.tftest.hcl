# Plans the stack against a fake provider: no key, no network. Run from
# tofu/stripe: tofu init -backend=false && tofu test

mock_provider "stripe" {
  mock_resource "stripe_price" {
    defaults = { id = "price_mock" }
  }
  mock_resource "stripe_tax_rate" {
    defaults = { id = "txr_mock" }
  }
  mock_resource "stripe_product" {
    defaults = { id = "prod_mock" }
  }
}

variables {
  state_passphrase = "synthetic-state-key-at-least-32-characters"
}

run "one_monthly_price_per_box_with_its_lookup_key" {
  command = plan

  assert {
    condition     = toset(keys(stripe_price.box)) == toset(keys(jsondecode(file("../../catalogue/boxes.json")))) && alltrue([for sku, p in merge(stripe_price.box, stripe_price.locked) : p.currency == "aud" && p.tax_behavior == "exclusive" && p.recurring[0].interval == "month"]) && stripe_price.box["personal"].lookup_key == "personal" && stripe_price.locked["team-server"].lookup_key == "team-server"
    error_message = "Each catalogue box has one monthly A$ price, ex GST, whose lookup_key is its product name."
  }

  assert {
    condition     = stripe_price.box["personal"].unit_amount == jsondecode(file("../../catalogue/boxes.json")).personal.draft_price_aud_month * 100
    error_message = "The price is the catalogue's draft amount in cents."
  }
}

run "one_time_credit_packs_gst_inclusive" {
  command = plan

  assert {
    condition     = length(stripe_price.pack) == 4 && alltrue([for sku, p in stripe_price.pack : p.lookup_key == sku && p.tax_behavior == "inclusive" && length(p.recurring) == 0])
    error_message = "Each credit pack is one one-time A$ price, GST inclusive, with its lookup key."
  }
}

run "credit_packs_in_the_worker_shape" {
  command = apply

  assert {
    condition = [for p in output.credit_packs : [p.sku, p.price_cents, p.commit_cents]] == [
      ["credits-100", 10000, 9091], ["credits-20", 2000, 1818], ["credits-200", 20000, 18182], ["credits-50", 5000, 4545],
    ]
    error_message = "CREDIT_PACKS commits are the price ex GST, rounded."
  }

  assert {
    condition     = alltrue([for p in output.credit_packs : p.price_id == "price_mock" && p.label != ""])
    error_message = "Each pack carries its price ID and label."
  }
}

run "webhook_only_the_handled_events" {
  command = plan

  assert {
    condition     = stripe_webhook_endpoint.console.url == "https://platform.arcforge.au/webhooks/stripe" && length(stripe_webhook_endpoint.console.enabled_events) == 7 && !contains(stripe_webhook_endpoint.console.enabled_events, "*")
    error_message = "One endpoint, the console webhook, with exactly the events the Worker handles."
  }
}

run "no_unrestricted_key" {
  command = plan
  variables {
    stripe_api_key = "sk_live_fixture"
  }
  expect_failures = [var.stripe_api_key]
}

run "no_sandbox_key_in_the_live_state" {
  command = plan
  variables {
    stripe_api_key = "rk_test_fixture"
  }
  expect_failures = [var.stripe_api_key]
}

run "the_team_server_coupon_waives_only_the_team_server" {
  command = apply

  assert {
    condition     = stripe_coupon.promo["arcforge-team-server"].percent_off == 100 && stripe_coupon.promo["arcforge-team-server"].duration == "forever" && length(stripe_coupon.promo["arcforge-team-server"].applies_to[0].products) == 1 && stripe_coupon.promo["arcforge-team-server"].applies_to[0].products[0] == stripe_product.box["team-server"].id
    error_message = "Our team server coupon is 100% off, for good, on the team server product only."
  }

  assert {
    condition     = stripe_coupon.promo["arcforge-team-server"].max_redemptions == 5 && stripe_coupon.promo["arcforge-team-server"].metadata["promotion"] == "arcforge-team-server" && stripe_coupon.promo["arcforge-team-server"].metadata["catalogue"] == "promotions"
    error_message = "The coupon has a use limit and the metadata the order runner checks."
  }

  assert {
    condition     = output.promotion_coupons["arcforge-team-server"].products == ["team-server"] && output.promotion_coupons["arcforge-team-server"].coupon == stripe_coupon.promo["arcforge-team-server"].id
    error_message = "The output gives the console the coupon and the products it covers."
  }
}

run "no_tax_or_portal_when_turned_off" {
  command = apply
  variables {
    tax_and_portal = false
  }

  assert {
    condition     = length(stripe_tax_rate.gst) == 0 && length(stripe_billing_portal_configuration.console) == 0 && output.gst_tax_rates == null
    error_message = "tax_and_portal = false makes no tax rate and no portal."
  }
}

# The default: the price lock needs GST on every live sale that takes money.
run "gst_ten_percent_both_ways" {
  command = apply

  assert {
    condition     = alltrue([for k, r in stripe_tax_rate.gst : r.percentage == 10 && r.country == "AU" && r.tax_type == "gst" && r.inclusive == (k == "inclusive")]) && length(stripe_tax_rate.gst) == 2
    error_message = "Two GST 10% Australia rates: exclusive for box prices, inclusive for credit packs."
  }

  assert {
    condition     = toset(keys(output.gst_tax_rates)) == toset(["exclusive", "inclusive"])
    error_message = "The console gets both rate IDs by name."
  }
}

run "portal_card_invoices_and_cancel_with_reason" {
  command = plan
  variables {
    tax_and_portal = true
  }

  assert {
    condition = (
      stripe_billing_portal_configuration.console[0].features.invoice_history.enabled &&
      stripe_billing_portal_configuration.console[0].features.payment_method_update.enabled &&
      stripe_billing_portal_configuration.console[0].features.subscription_cancel.enabled &&
      stripe_billing_portal_configuration.console[0].features.subscription_cancel.mode == "at_period_end" &&
      stripe_billing_portal_configuration.console[0].features.subscription_cancel.cancellation_reason.enabled &&
      length(stripe_billing_portal_configuration.console[0].features.subscription_cancel.cancellation_reason.options) == 8 &&
      !stripe_billing_portal_configuration.console[0].features.subscription_update.enabled
    )
    error_message = "The portal changes the card, shows invoices and cancels at the end of the month with a reason step; resize goes through the console."
  }
}

run "short_managed_product_descriptions_leave_draft_prices_unchanged" {
  command = plan
  assert {
    condition     = stripe_product.box["personal"].description == "Your own managed AI agent." && stripe_product.box["team-server"].description == "An AI assistant for every person on your team." && stripe_product.box["team-server"].name == "Ultra" && stripe_product.credits.description == "Prepaid credit for Arc Forge usage."
    error_message = "Managed products have one short factual description, without changing the strict catalogue schema."
  }
  assert {
    condition     = stripe_price.box["personal"].metadata["price_state"] == "draft"
    error_message = "Presentation changes do not release draft prices."
  }
}

run "team_price_locked_at_497_with_gst" {
  command = plan
  assert {
    condition = (
      stripe_price.box["team"].unit_amount == 45182 &&
      stripe_price.box["team"].tax_behavior == "exclusive" &&
      stripe_price.box["team"].lookup_key == "team" &&
      stripe_price.box["team"].active &&
      stripe_price.box["team"].metadata["price_state"] == "locked" &&
      !contains(keys(stripe_price.locked), "team")
    )
    error_message = "Team sells at A$451.82 a month ex GST (A$497 with GST, Samuel 23 November 2026): one active price that holds the lookup key team."
  }
}

run "team_annual_price_two_months_free" {
  command = plan
  assert {
    condition = (
      stripe_price.annual["team"].unit_amount == 451818 &&
      stripe_price.annual["team"].tax_behavior == "exclusive" &&
      stripe_price.annual["team"].recurring[0].interval == "year" &&
      stripe_price.annual["team"].lookup_key == "team-annual" &&
      stripe_price.annual["team"].metadata["sku"] == "team" &&
      toset(keys(stripe_price.annual)) == toset(["team"])
    )
    error_message = "Team sells by the year at A$4,518.18 ex GST (A$4,970 with GST, 2 months free), metadata sku team so the runner builds the same box."
  }
}

run "team_server_price_locked_at_samuels_price" {
  command = plan
  assert {
    condition = (
      stripe_price.locked["team-server"].unit_amount == 1394000 &&
      stripe_price.locked["team-server"].tax_behavior == "exclusive" &&
      stripe_price.locked["team-server"].lookup_key == "team-server" &&
      stripe_price.locked["team-server"].metadata["price_state"] == "locked" &&
      toset(keys(stripe_price.locked)) == toset(["team-server"])
    )
    error_message = "The team server sells at the price Samuel locked on 16 November 2026: A$13,940 a month, ex GST, a new price that takes the lookup key."
  }
  assert {
    condition = (
      stripe_price.box["team-server"].unit_amount == 1146500 &&
      !stripe_price.box["team-server"].active &&
      stripe_price.box["team-server"].metadata["price_state"] == "archived"
    )
    error_message = "The old draft price keeps its amount (no replace) and is archived in place, so the lock is one create and one update."
  }
  assert {
    condition     = output.box_price_ids["team-server"] == stripe_price.locked["team-server"].id
    error_message = "The console sells the locked price."
  }
}
