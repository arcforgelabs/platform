# Stripe: products, prices, coupons and the console webhook

Stripe's **live** objects for the console checkout and credit top-ups, from
`catalogue/`. Samuel, 13 November 2026: skip the
sandbox; go-live drips in. A sandbox, if one comes back, is its own stack
with its own state, never this one.

```text
catalogue/boxes.json         -> one product + one monthly A$ price per box
                                (ex GST, lookup_key = product name)
catalogue/credit-packs.json  -> product "Arc Forge credits" + one one-time
                                A$ price per pack (GST inclusive)
catalogue/promotions.json    -> one coupon per entry, limited to the named
                                boxes and to max_redemptions uses
                             -> webhook endpoint https://<console>/webhooks/stripe
                                with the 7 events ui/worker/checkout.ts handles

outputs: box_price_ids     -> tofu/console TF_VAR_checkout_price_ids
         credit_packs      -> tofu/console TF_VAR_credit_packs (CREDIT_PACKS binding)
         webhook_secret    -> tofu/console TF_VAR_stripe_webhook_secret
                              (sensitive; register row stripe-live-webhook-secret)
         promotion_coupons -> tofu/console TF_VAR_checkout_coupons
                              (CHECKOUT_COUPONS binding)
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

A lock goes through the gateway's bounded apply, which admits only creates
and updates. A new amount at the same address would be a replace, so a lock
is one create and one update instead: `stripe_price.locked[<sku>]` is the
new price at the catalogue amount and takes the lookup key, and
`stripe_price.box[<sku>]` keeps its old amount (`local.archived_box_prices`)
and is archived in place (`active = false`). `box_price_ids` then names the
locked price. The team server was locked this way on 16 November 2026
(A$11,465 draft to A$13,940).

## GST and the customer portal

`tax_and_portal` (on by default) makes two GST 10% Australia tax rates and
one customer portal configuration (#815):

```text
gst_tax_rates.exclusive -> each box line in Checkout (prices are ex GST);
                           the subscription keeps it on every invoice
gst_tax_rates.inclusive -> each credit pack line (prices include GST;
                           the total stays the pack price)
portal                  -> card change, invoice history and cancel; the
                           buyer may add an address and a tax ID (ABN).
                           Cancel ends at the end of the paid month and
                           asks why (8 reasons and a comment; the webhook
                           saves it). No plan change: resize goes through
                           the console.
```

`platform-console stripe-values` places `gst_tax_rates` in both console env
files (`TF_VAR_gst_tax_rates`, the `GST_TAX_RATES` binding). Until it is
there, the Worker sells live only a fully waived order (a coupon 100% off,
forever, as Stripe reports it). Any other live sale, a part discount or a
first-invoice waiver too, takes money and is refused (`ui/worker/checkout.ts`).

The price lock needs it: a live sale that takes money needs GST on its line.
The live keys of 14 November 2026 lack the two rights, so the order is: Arc
adds Tax Rates and Customer portal to both restricted keys, read on the plan
key and write on the apply key (register rows `stripe-tofu-live-plan` and
`stripe-tofu-live-apply`); then one apply of this stack, one
`stripe-values`, and one apply of `tofu/console` (Deploy record). Arc Forge
must be registered for GST before this apply: a business that is not
registered must not charge GST. Off-switch: `tax_and_portal = false`, then
one apply.

Smart Retries and "after all retries fail" are account settings that the
API does not set. Arc sets them in the Stripe dashboard (Billing, Revenue
recovery): retries for one week, then cancel the subscription. The
missed payment lock (#819) acts on `invoice.payment_failed` from day 0.

## Stripe Tax: GST only in Australia

Samuel, 16 November 2026: charge GST only to buyers in Australia. With
`tofu/console` `stripe_tax` (on by default) the console asks Checkout for
Stripe Tax (`automatic_tax`), the billing address and an optional tax ID
(ABN), and puts no fixed rate on the line. Stripe Tax collects only where
the account has a tax registration, and we have one, for Australia, so:

```text
billing address in Australia -> GST 10% (box: added; credit pack: inside the price)
billing address abroad       -> no GST (an export of a digital service)
```

A subscription keeps automatic tax on each later invoice. A credit pack's
credit is the price less the GST that Stripe charged (A$45.45 of A$50 in
Australia, A$50 abroad). Stripe charges about 0.5% of each payment for this
(Samuel's card). The fixed `gst_tax_rates` stay for `stripe_tax = false`.

Account settings that the API does not set in this stack, Arc in the Stripe
dashboard (Tax): the head office address, the default tax code (software as
a service) and the tax registration for Australia (GST). The Worker sells
live only while that registration is active: the console key reads it (Tax
registrations Read). Without it, only a fully waived order sells. This is
general tax information: Samuel confirms the edge cases with his accountant.

## Credentials

Names only, `root:root 0600` on prod-forge-gateway in
`/etc/arcforge/secrets/platform/`.

| File | Contents |
|---|---|
| `plan/stripe.env` | `TF_VAR_stripe_api_key`: restricted live key, Products, Prices, Coupons and Webhook Endpoints Read (row `stripe-tofu-live-plan`). `AWS_*`: Item Read on `arcforge-platform-tfstate-stripe` only. |
| `apply/stripe.env` | `TF_VAR_stripe_api_key`: restricted live key, the same four Write (row `stripe-tofu-live-apply`). `AWS_*`: Item Write on the state bucket only. |

`place-key` takes only an `rk_live_` key here, and only into these two files.
The provider refuses no key by itself, so the stack's variable does: no
unrestricted key and no sandbox key reaches the live state. Arc makes the
keys in the Stripe dashboard (browser work is Arc's) and places them.

## Apply

By Deploy record from the gateway: apply `tofu/bootstrap` for the `stripe`
state bucket, `platform-tofu new-state-key tofu/stripe`, mint the R2 keys,
place the two Stripe keys, then `platform-tofu apply tofu/stripe <main commit>`. Then
`sudo -n platform-console stripe-values main` reads this stack's outputs as
root and places the webhook secret (apply/console.env), the box price IDs,
the credit packs and the coupons (plan and apply) with `place-key`; the
secret never reaches an operator. Then apply `tofu/console`. Repeat both
after a price or promotion change.

On Arc's route each of these steps is a fixed job
([first team server order jobs](../../docs/gateway-operator-route.md#first-team-server-order-jobs-1166)):
`1166 order-stripe-state-key`, `1166 order-state-setup` (the state buckets
and the two R2 state keys with one approval; or `1166 order-state-buckets`,
then `1166 order-stripe-state-keys`, step by step),
`1166 order-place-key-stripe-plan` and `1166 order-place-key-stripe-apply`
(the two restricted keys), `1118 tofu-apply-stripe`,
`1166 console-stripe-values` and `1118 tofu-apply-console`. The state key's
ciphertext goes into `secrets/tofu-state/stripe.sops.yaml` in a reviewed pull
request, and a role run installs it, before the first apply.

## Grants and coupons

Samuel, 12 and 13 November 2026: a waived price or a deal is a Stripe coupon,
never a field of ours, and nobody types a code (a code can be guessed).

```text
staff (Owner of the Arc Forge account, after the YubiKey step-up)
  -> PUT /api/staff/high/accounts/<id>/grants/<product> {promotion}
     (read: GET /api/staff/accounts/<id>/grants; the step-up is a fresh
      sign-in with a security key at /api/staff/high/ready, 15 minutes,
      ui/worker/staff.ts)
     -> D1 account_grants (the authority) + account_audit row
buyer (Owner of the account) -> Buy
  -> checkout.ts admit: grant -> promotion -> this stack's coupon
     -> Stripe Checkout Session with discounts[0].coupon
        (A$0 with a 100% coupon: Stripe asks for no card, marks it paid)
order runner -> reads the subscription and the coupon again from Stripe:
     free only when one discount, 100%, whose metadata names a promotion of
     catalogue/promotions.json that covers the product
```

In live mode a locked price is on sale to every account. A draft price
sells only to an account with a grant. The first grant is in the migration
(`ui/worker/migrations/0007_account_grants.sql`): `arcforge-team-server` for
the Arc Forge account's `team-server`, 100%, at most
5 uses. `max_redemptions` is the hard cap if the console is ever wrong.

## Tests

```bash
tofu -chdir=tofu/stripe init -backend=false -lockfile=readonly && tofu -chdir=tofu/stripe test
```
