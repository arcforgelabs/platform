# Plans the stack against a fake provider: no key, no network. Run from
# tofu/stripe: tofu init -backend=false && tofu test

mock_provider "stripe" {
  mock_resource "stripe_price" {
    defaults = { id = "price_mock" }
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
    condition     = toset(keys(stripe_price.box)) == toset(keys(jsondecode(file("../../catalogue/boxes.json")))) && alltrue([for sku, p in stripe_price.box : p.lookup_key == sku && p.currency == "aud" && p.tax_behavior == "exclusive" && p.recurring[0].interval == "month"])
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

run "no_live_or_unrestricted_key" {
  command = plan
  variables {
    stripe_api_key = "sk_live_fixture"
  }
  expect_failures = [var.stripe_api_key]
}

run "the_team_server_code_waives_only_the_team_server" {
  command = apply

  assert {
    condition     = stripe_coupon.promo["arcforge-team-server"].percent_off == 100 && stripe_coupon.promo["arcforge-team-server"].duration == "forever" && length(stripe_coupon.promo["arcforge-team-server"].applies_to[0].products) == 1 && stripe_coupon.promo["arcforge-team-server"].applies_to[0].products[0] == stripe_product.box["team-server"].id
    error_message = "Our team server code is 100% off, for good, on the team server product only."
  }

  assert {
    condition     = alltrue([for k, p in stripe_promotion_code.promo : p.promotion[0].type == "coupon" && p.max_redemptions == stripe_coupon.promo[k].max_redemptions])
    error_message = "Each code is one coupon, with the same redemption limit."
  }

  assert {
    condition     = output.promotion_codes["arcforge-team-server"].code == "ARCFORGE-TEAM-100"
    error_message = "The output gives the code the checkout takes."
  }
}
