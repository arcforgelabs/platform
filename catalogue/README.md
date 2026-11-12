# Box catalogue

The order runner (`platform-order-runner`, platform#1078) reads these two files from main. Nothing else decides what a paid order builds.

| File | What it holds |
| --- | --- |
| `boxes.json` | One entry per product name (the checkout `sku`): `label`, `build` (`standard` or `team-server`; the build types in `BUILDS` of the runner), `price_state` and `draft_price_aud_month`. |
| `test-accounts.json` | The accounts for which a test-mode order may build a box. A test-mode payment is free, so no other account gets one. |

## Draft prices

Samuel, 12 November 2026: build everything with draft prices now and lock the prices as the last step.

- `price_state: draft` means the price can still change. The runner refuses a live-mode order for that product. Test-mode orders for a listed test account still build.
- `price_state: locked` is set in one reviewed pull request when Samuel locks the price. That pull request also names the Stripe price.
- Each product's Stripe price, test or live, has `lookup_key` set to the product name. The runner asks Stripe for the subscription and refuses it unless it holds exactly one of that price, so the console cannot name another product than the one paid for.
- `draft_price_aud_month` is a note for people: A$ a month, ex GST, per server. The amount the customer pays is the Stripe price, never this number.

The draft numbers come from the Price Analysis page of the API Pricing thread (12 November 2026): Personal (Plus) A$865, Team server A$11,465 (no AI, up to 20 users). That thread owns them.
