# Stripe: products, prices and the console webhook

Stripe's sandbox (test mode) objects for the console checkout and credit
top-ups, from `catalogue/` (platform#815, #1078). Live mode is not in this
stack: it gets its own state key, keys and Deploy record after Samuel locks
the prices.

```text
catalogue/boxes.json         -> one product + one monthly A$ price per box
                                (ex GST, lookup_key = product name)
catalogue/credit-packs.json  -> product "Arc Forge credits" + one one-time
                                A$ price per pack (GST inclusive)
                             -> webhook endpoint https://<console>/webhooks/stripe
                                with the 7 events ui/worker/checkout.ts handles

outputs: box_price_ids  -> tofu/console TF_VAR_checkout_price_ids
         credit_packs   -> tofu/console TF_VAR_credit_packs (CREDIT_PACKS binding)
         webhook_secret -> tofu/console TF_VAR_stripe_test_webhook_secret
                           (sensitive; register row stripe-sandbox-webhook-secret)
```

## Draft prices

Samuel, 12 November 2026: build with draft prices and lock them last. The
amounts are the catalogue's `draft_price_aud_month` and `price_cents`. A
changed amount is a new Stripe price that takes the lookup key
(`transfer_lookup_key`); Stripe never deletes a price, so the old one is
archived. A subscription keeps the price it was made with; the order runner
reads the product from the price's `metadata.sku`, which never moves. Stripe
refuses to change `tax_behavior` on a price, so change it only with a new
lookup key.

Not in this stack yet (#815): the customer portal settings, the GST tax rate
and Smart Retries. The checkout does not use them in test mode.

## Credentials

Names only, `root:root 0600` on prod-forge-gateway in
`/etc/arcforge/secrets/platform/`.

| File | Contents |
|---|---|
| `plan/stripe.env` | `TF_VAR_stripe_api_key`: restricted sandbox key, Products, Prices and Webhook Endpoints Read (row `stripe-tofu-sandbox-plan`). `AWS_*`: Item Read on `arcforge-platform-tfstate-stripe` only. |
| `apply/stripe.env` | `TF_VAR_stripe_api_key`: restricted sandbox key, the same three Write (row `stripe-tofu-sandbox-apply`). `AWS_*`: Item Write on the state bucket only. |

`place-key` takes only an `rk_test_` key, and only into these two files.
The provider refuses no live key by itself, so the stack's variable does.

## Apply

By Deploy record from the gateway: apply `tofu/bootstrap` for the `stripe`
state bucket, `platform-tofu new-state-key tofu/stripe`, mint the R2 keys,
place the two Stripe keys, then `platform-tofu apply tofu/stripe`. Then
`sudo -n platform-console stripe-values main` reads this stack's outputs as
root and places the webhook secret (apply/console.env), the box price IDs and
the credit packs (`TF_VAR_credit_packs`, plan and apply) with `place-key`; the secret never reaches an operator.
Then apply `tofu/console`. Repeat both after a price change.

## Tests

```bash
tofu -chdir=tofu/stripe init -backend=false -lockfile=readonly && tofu -chdir=tofu/stripe test
```
