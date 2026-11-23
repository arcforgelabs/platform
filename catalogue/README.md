# Box catalogue

The order runner (`platform-order-runner`) reads these two files from main. Nothing else decides what a paid order builds.

| File | What it holds |
| --- | --- |
| `boxes.json` | One entry per product name (the checkout `sku`): `label`, `build` (`standard`, `team-server` or `team-cloud`; the build types in `BUILDS` of the runner), `price_state`, `draft_price_aud_month` and optional `router_budget_aud_month` (the box's monthly model allowance on the shared ClawRouter; no field = no router policy). |
| `credit-packs.json` | One entry per credit pack (the top-up `sku`): `label`, `price_state` and `price_cents` (A$ cents, GST inclusive, one-time). tofu/stripe makes its price; the commit is `price_cents / 1.1`, rounded. |
| `promotions.json` | The deals: each is one Stripe coupon (tofu/stripe) with `percent_off`, `duration`, the `products` it covers and `max_redemptions`. Nobody types a code. Staff give an account a grant in the console database (`account_grants`); the checkout applies the coupon; the order runner accepts a free live order only when Stripe shows one of these coupons (Samuel, 13 November 2026). |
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

New offer (Samuel, 23 November 2026): three cards on the website. **Team** (`team`) is the middle plan at **A$497 a month with GST**: `draft_price_aud_month` 451.82 ex GST, Stripe Tax adds 10% for an Australian buyer, so the total is A$497.00. It is `locked` from its first price, so `tofu/stripe` makes one price that holds the lookup key (no archived draft). It builds `team-cloud` (Samuel, 23 November 2026): one Vultr VX1 cloud instance `vx1-m-2c-16g-120s` in Sydney (2 vCPU, 16 GB, about US$70 a month) and a 40 GB NVMe block volume for worktrees (Btrfs, noatime, about US$4 a month), in tofu/modules/team-cloud. Both grow in place later. It is not bare metal, because the bare metal team server alone costs about A$450 a month. Its AI allowance (`router_budget_aud_month`) is A$100 a month at our cost (Samuel, 23 November 2026). **Starter** A$69 with GST is not on sale: the website shows Notify me (list `starter`) and it opens when 5 or more people sign up. **Enterprise** has no price on the card. Team is also sold by the year with 2 months free (Samuel, 23 November 2026): A$4,970 with GST, A$4,518.18 ex GST, in `annual_box_prices` of tofu/stripe (lookup key `team-annual`, metadata sku `team`). The console does not sell the yearly price yet. Samuel made an A$497 price by hand in Stripe before this; the runner does not use it, because it has no `team` lookup key.

## Stripe prices

`tofu/stripe` makes one Stripe product and price for each entry in `boxes.json` (monthly, A$, ex GST, from `draft_price_aud_month`) and in `credit-packs.json` (one-time, GST inclusive). Each price's `lookup_key` is the entry name. A changed amount makes a new price that takes the lookup key; the old price is archived, never deleted. Sandbox (test mode) only, until Samuel locks the prices.
