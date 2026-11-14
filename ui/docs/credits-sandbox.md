# Prepaid credits slice: top-up to Metronome commit

Source only. No provider resources, Worker bindings, D1 migration or deployment
have been activated. The design is the credits design page (12 Nov 2026). The
supplier approval is arcforgelabs/business#211. This is build step 3: the
top-up webhook.

## What it does

- `POST /api/accounts/:id/topups {sku}` (the Owner only, `boxes.buy`) writes a
  `credit_topups` row first. It then opens Stripe Checkout in payment mode for
  one credit pack, with no saved card, a tax invoice and adaptive pricing off.
  The Stripe idempotency key is the row ID.
- The signed `checkout.session.*` event of a payment-mode session with a
  `topup_id` goes to `credits.ts`. The event only names the top-up. The Worker
  reads the session again from Stripe and checks the mode, the top-up, AUD and
  the pack price. It adds a Metronome commit only when the session is `paid`.
- One Metronome customer and contract for each account. The account ID is the
  customer's ingest alias, so usage events name the account. The contract
  uniqueness key is `credits-<account>`. They are made at the first paid
  invoice of a plan (`meterAccount`, from the `invoice.paid` webhook of an
  order of an account), or at the first top-up, whichever comes first. A
  plan-only account is metered too. A Metronome failure never fails the plan
  webhook: the next paid invoice tries again. With credits not configured for
  the Stripe mode, nothing is made.
- The commit is PREPAID, priority 10, with the pack's `commit_cents` (the price
  less GST: A$50 gives A$45.45). It lasts 2 years from the hour of payment. It
  has no invoice schedule, because Stripe Checkout already took the money. The
  edit uniqueness key `topup-<id>` makes a repeat answer 409. A lost answer is
  recovered by reading the contract, never by a second commit.

## Proof

- Worker tests (`worker/credits.test.ts`): the real Worker, a real D1 and the
  Stripe and Metronome wire boundary. They cover one commit of the right amount
  and life with no invoice, repeat events, a lost Metronome answer, an unpaid or
  failed payment, a wrong amount, an unknown top-up, a forged signature and the
  fail-closed mode.
- Live Metronome sandbox, 12 Nov 2026: `ensureContract` and `addCommit` made a
  customer, a contract and one A$45.45 commit to 2028-11-12. A second run with
  the stored IDs cleared found the same contract and commit (409 on both keys).
- Not proven: a real paid Checkout session. Stripe's bot check blocks headless
  Checkout, so a person pays one sandbox top-up in a browser.

## Step 4: the claw day charge and the stop at zero

- `claw-day.ts` charges a pay-as-you-go claw one claw day for each UTC day.
  `chargeClawDay` answers `charged`, `already` or `short`. On `short` the
  caller pauses the claw (backup to R2, box removed); a new top-up lets it
  start again.
- The credit left is counted in D1, not read from Metronome, because Metronome
  counts use some minutes late. It is the paid commits that have not ended,
  less every `credit_usage` row (`0006_credit_usage.sql`). A row is written
  before its event, so it counts at once, and a retry sends the same
  transaction ID (`clawday-<claw>-<day>`), which Metronome keeps once.
- The draft claw day is A$12 with GST, so 1091 cents against the credit. The
  Metronome rate card must hold the same amount (A$10.91) for `claw_day`.
- Not wired yet: the daily job that lists running pay-as-you-go claws and the
  pause itself. Both wait for the pay-as-you-go claw in the order runner.

## Activation gates (separate Deploy records)

- Apply `worker/migrations/0004_credit_topups.sql` and `0006_credit_usage.sql`
  with the checkout migrations.
- Bindings: `CREDITS_MODE = "sandbox"`, `CREDIT_PACKS` (sku, label, price_id,
  price_cents, commit_cents; one-time AUD prices with GST included),
  `METRONOME_CONFIG` (rate_card_id, credit_product_id, credit_type_id) and the
  secret `METRONOME_API_KEY`. `tofu/console` gives them with `credits = true`
  (`credits.tf`, README "Prepaid credits"). The console key is the planned
  register row `metronome-sandbox-console-key`. Any missing binding fails
  closed with 503.
- Live mode is not supported: the Stripe key must be a test key and
  `CREDITS_MODE` must be `sandbox`. Live needs Samuel's go and its own change.
- Later steps: the claw day charge and check, the pause at zero, the balance
  page, usage events to Metronome and the ClawRouter budget link.
