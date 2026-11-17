# Box catalogue

The order runner (`platform-order-runner`) reads these two files from main. Nothing else decides what a paid order builds. `twilio-box meter` reads `phone.json`.

| File | What it holds |
| --- | --- |
| `boxes.json` | One entry per product name (the checkout `sku`): `label`, `build` (`standard` or `team-server`; the build types in `BUILDS` of the runner), `price_state`, `draft_price_aud_month` and optional `router_budget_aud_month` (the box's monthly model allowance on the shared ClawRouter; no field = no router policy). |
| `credit-packs.json` | One entry per credit pack (the top-up `sku`): `label`, `price_state` and `price_cents` (A$ cents, GST inclusive, one-time). tofu/stripe makes its price; the commit is `price_cents / 1.1`, rounded. |
| `promotions.json` | The deals: each is one Stripe coupon (tofu/stripe) with `percent_off`, `duration`, the `products` it covers and `max_redemptions`. Nobody types a code. Staff give an account a grant in the console database (`account_grants`); the checkout applies the coupon; the order runner accepts a free live order only when Stripe shows one of these coupons (Samuel, 13 November 2026). |
| `phone.json` | `cap_usd_month`: the draft spend stop for one box's Twilio sub-account, in US$ (Twilio bills in US$). `twilio-box meter` suspends a sub-account whose cost this month passes it (docs/plans/customer-phone-numbers.md). |
| `router.json` | `router_aud_per_usd`: the draft A$ per US$ that turns `router_budget_aud_month` into the router's microUSD budget (platform-clawrouter). `box_template`: the providers and models every box policy may call (`platform-clawrouter ensure-box`). |
| `plan-copy.json` | The plan card's sub line (`summary`) for each product name. tofu/stripe makes it the Stripe product description; tofu/console gives it to the console plan list. It is not in `boxes.json`, because the order runner admits no other field there. |
| `test-accounts.json` | The accounts for which a test-mode (sandbox) order may build a box. A test-mode payment is free, so no other account gets one. `c0test` is the golden test box; `c235hc` is Arc Forge itself. Live orders do not use this list. |

## Draft prices

Samuel, 12 November 2026: build everything with draft prices now and lock the prices as the last step.

- `price_state: draft` means the price can still change. In live mode the checkout does not sell that product, and the runner refuses a live order for it, unless one of our coupons (a staff grant) made the invoice A$0. A `locked` price is on sale to every account. Test-mode orders for a listed test account still build.
- `price_state: locked` is set in one reviewed pull request when Samuel locks the price. That pull request also names the Stripe price.
- Each product's Stripe price, test or live, has `lookup_key` and `metadata.sku` set to the product name. The runner asks Stripe for the subscription and refuses it unless it holds exactly one price of that product (`metadata.sku`, or `lookup_key` when the price has no sku), so the console cannot name another product than the one paid for. An old price keeps its `metadata.sku` after a new price takes the lookup key.
- `draft_price_aud_month` is a note for people: A$ a month, ex GST, per server. The amount the customer pays is the Stripe price, never this number.

The draft numbers come from the Price Analysis page of the API Pricing thread (12 November 2026): Personal (Plus) A$865, Team server A$11,465 (no AI, up to 20 users). That thread owns them.

Locked on 16 November 2026 (Samuel): **Team server, A$13,940 a month + GST** (the plan "Developer ultra" on the price page: Vultr bare metal `vbm-6c-32gb-amd`, DeepSeek V4.1 Flash, 82% margin). Its `router_budget_aud_month` is A$2,010, the AI part of the page's A$2,471 cost (the box is A$439.03 + A$21.60 for one user). Its `draft_price_aud_month` field holds the locked amount: the runner admits no other field name. The Stripe price is the one with lookup key `team-server` after the next tofu/stripe apply; the old A$11,465 price is archived. Personal stays draft: the console shows it as not on sale. The other plans of the price page need a Vultr cloud server build first.

Plan names (Samuel, 16 November 2026, scheme B): **Starter** A$415 (was Business lite; the same tools, with a smaller AI allowance), **Standard** A$870 (was Developer lite), **Pro** A$1,925 (was Developer heavy) and **Ultra** A$13,940 (was Developer ultra; the product name `team-server`, label `Ultra`). The product name (`sku`) stays `team-server`: it is the Stripe lookup key and the runner's key. The customer sees AI use only as a percentage of the plan's allowance, never its amount.

## Stripe prices

`tofu/stripe` makes one Stripe product and price for each entry in `boxes.json` (monthly, A$, ex GST, from `draft_price_aud_month`) and in `credit-packs.json` (one-time, GST inclusive). Each price's `lookup_key` is the entry name. A changed amount makes a new price that takes the lookup key; the old price is archived, never deleted. Sandbox (test mode) only, until Samuel locks the prices.
