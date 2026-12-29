# Test checkout slice — console#44

Source only. No provider resources, real catalogue, price, D1, queue or deployment
have been activated. Related platform work: #814, #815, #818.

## Ownership and public boundary

The existing Worker serves public /buy, /buy/status, /checkout/* and
/webhooks/stripe. Every /api/* route keeps its existing Cloudflare Access checks.
Only the two buy pages allow the Turnstile script/frame in CSP. Platform must
separately configure Access bypass for these exact public paths, not /api/*.

Official Stripe SDK. The key's prefix sets the mode: a restricted live key
(rk_live_) or a sandbox key (rk_test_; sk_test_ is also accepted for
compatibility). Unrestricted live, organization, publishable and unknown key
prefixes are rejected, and so are events, prices and provider responses from
the other mode.

Live mode (Samuel, 13 November 2026: go-live drips in). A locked catalogue
price is on sale to every account. A draft price sells only to an account
with a staff grant: a row of the D1 table `account_grants`
(migrations/0007), set by an Owner of the staff account through
`/api/staff/high/accounts/:id/grants/:sku` after the YubiKey step-up
(routes/grants.ts, staff.ts; read at `/api/staff/accounts/:id/grants`), each change in
`account_audit`. The Worker puts the grant's coupon on the Checkout Session
(`discounts`), fixed on the order row for an exact replay. No person types a
code, so `allow_promotion_codes` is never set. A restricted live key also
needs Coupons: Read.
[Stripe recommends restricted keys](https://docs.stripe.com/keys) over unrestricted
secret keys. The source requires Checkout Sessions: Write (create/retrieve),
Prices: Read, Subscriptions: Read, Invoices: Read and Payment Intents: Read
(expanded payment-failure facts). The live Dashboard form has no separate
Invoice Payments row (Deploy #1294, 15 Nov 2026), so the invoice payments
list of an open invoice is expected under Invoices: Read; not yet proven by
a live call. No product/price creation,
refund, payout, account administration or customer write API is called directly.
Confirm the sandbox Dashboard permission dependencies and expanded-resource
access with real acceptance before activation; this list grants no new access.
Webhook signature verification uses the separate endpoint signing secret.
CHECKOUT_CATALOGUE is server-owned JSON of {sku,label,price_id}; absent means [].
No real SKU or price is included. Browser input selects a SKU, never a price,
tenant or owner. Stripe Checkout displays the provider price before payment.

POST /checkout/orders verifies exact Origin, native rate limiter and server-side
Turnstile hostname + action=checkout, then verifies that the server-selected Stripe
price is active, recurring and in test mode before admission. It writes a D1 order
with immutable price
and origin and a hashed random capability before any Stripe creation. The
Secure/HttpOnly/SameSite=Strict host-only cookie grants status/session access.
The browser then navigates to status; Continue this checkout creates or resumes
the Stripe session. Two steps intentionally retain a recovery page before any
uncertain provider effect. The return URL carries no payment authority.

Session creation uses checkout-v1-ORDER_UUID. All effect parameters are pinned.
Retry uses the same order/key, including after a lost response and later price
archival; reconciliation never repeats the mutable active-price admission check. Uncertain orders
older than 23 hours fail closed before Stripe can prune its 24-hour key. No
automatic new purchase follows an error. One browser cookie retains one current
order; clearing/replacing it loses self-service access (support recovery is not
implemented). Catalogue changes never change an existing order's price.

Status re-fetches current Checkout session, subscription and latest invoice,
checks test mode/order/price, and reports pending, failure or payment confirmed.
Payment confirmed never means provisioned. Asynchronous events cannot overwrite
current Stripe facts. No polling is hidden; Refresh is a real provider re-check.

## Provisional backend contract — NOT build authority

The producer uses the single platform provisioning queue, not a new provisioner:

    {schema_version:1, source:'stripe', event_id, subscription_id, order_id}

Backend owner agreement is pending. This reference is an untrusted wake-up hint.
The backend MUST re-fetch the current Stripe event/invoice/subscription, verify
test mode, current payment/entitlement, the durable order/catalogue and trusted
tenant/owner binding, then use durable effect idempotency before provisioning.
Checkout metadata and a paid email are NOT tenant authority. There is deliberately
no tenant authority field or backend implementation in this repository. Backend
needs an agreed read path to the durable order and trusted owner-binding policy
before activation. Do not provision while that contract remains unresolved.

Supported events: checkout.session.completed, async_payment_succeeded,
async_payment_failed; invoice.paid, invoice.payment_failed;
customer.subscription.updated/deleted. Raw UTF-8 bodies are bounded to 256 KiB
and verified with the SDK (300s tolerance); event IDs deduplicate. D1 batch commits
the event receipt and outbox atomically. A send precedes marking sent_at; crashes
may duplicate delivery, never justify duplicate backend effects. No event ordering
assumption is made. Unknown event types are acknowledged without provisioning.

The order runner (platform-order-runner) is the backend. It reads
paid orders from D1 through the runner API and re-fetches every Stripe fact, so
PROVISIONING_QUEUE is optional: with no queue bound, the webhook still commits
the receipt and outbox row, and the row stays unsent as a record.
When a queue is bound, webhook retries and the Worker's scheduled handler drain
unsent rows through the SAME queue (50 per invocation). Platform must configure a frequent cron and an
alert for backlog/drain errors; there is no public replay/admin endpoint. Durable
receipt/outbox retention and support reconciliation are activation decisions.

## Activation gates (separate Deploy records)

- No actual Stripe sandbox acceptance: no key is available. Wire-stub runtime
  tests are not a sandbox acceptance receipt.
- Configure CHECKOUT_DB; apply worker/migrations/0001_checkout.sql. Configure
  PROVISIONING_QUEUE to the existing backend queue and a retry cron. No bindings
  or cron are added to local/release wrangler.jsonc by this source change.
- Configure CHECKOUT_ORIGIN (exact HTTPS origin), CHECKOUT_LIMITER (native binding),
  TURNSTILE_SITE_KEY and secret TURNSTILE_SECRET_KEY, secret STRIPE_SECRET_KEY
  (test only) and STRIPE_WEBHOOK_SECRET. Missing protection fails closed.
- Backend independently proves current-fact validation, trusted owner binding,
  durable effect idempotency, async payment and replay handling on that queue.
- First TEST catalogue/price and first webhook endpoint require separate Deploy
  approvals/proof. Register only supported event types with this SDK's API version.
- LIVE mode is not supported by this code and needs a separate design/approval,
  implementation and Deploy gate. No flag silently enables it.
- Existing-customer portal, account linkage, resize and destroy remain deferred
  until trusted owner binding is available. This slice does not modify them.

## Authenticated embedded claw purchase (#1280)

The signed-in BuyBox (first account and existing Owner) now reserves an order
with a caller UUID before any subscription/session creation. It returns only
an order reference, then opens /purchase/:order (with ?account=:id for an
existing account). /create-agent selects only accounts currently owned by the
buyer; the server rechecks that role on every payment resume. The first buyer
retains their first-order route after a paid webhook binds the new account.
The tab retains only the bounded selection, request UUID and acknowledged order
reference. An uncertain admission replays the UUID; acknowledged admission
resumes the order even if navigation failed. Only server-confirmed payment
clears that matching intent, so a later explicit purchase with identical inputs
gets a new request. Completion callbacks, complete sessions, pending/failure and
viewing another order never clear it; old order URLs remain durable.

POST /api/orders/:order/session is restricted to that exact first buyer.
POST /api/accounts/:account/orders/:order/session requires current Owner
rights, not member status rights. Both inherit authenticated Origin/JSON/body
checks and the per-buyer limiter. Their no-store response contains only the
embedded client secret and publishable key, a validated existing hosted URL,
or a complete/expired state. Client secrets remain in component memory, never
in URLs, browser storage, query caches, status responses or telemetry. Stripe
owns card entry in its iframe. The official @stripe/stripe-js loader uses
createEmbeddedCheckoutPage, supported by server SDK 23.1.0's embedded_page.

Migration 0008_embedded_checkout.sql must run through the admitted
console-migrate owner before deploying this code. This migration is necessary
to distinguish legacy effects and enforce unique admission plus immutable
provider requests across restarts; the current catalogue cannot reconstruct a
historical request. Scope is already part of selection, not a separate column.
New version-2 orders hold
an immutable exact Stripe-create snapshot, original mode, selection and scoped
buyer request ID. Concurrent admission and lost responses resolve to the same
order. A resume uses checkout-v2-<order> and the same serialized parameters,
including price, quantity, coupon, GST, origin and return path, irrespective of
subsequent configuration changes. A lost provider/DB acknowledgement replays
that same request only inside 23 hours; beyond that it requires reconciliation.
A known session is retrieved, never replaced on reload, completion or expiry.
Browser callbacks never mark payment paid, make accounts or provision agents.
Payment state comes from Stripe; setup pending/in progress/ready/stopped comes
from runner_orders. Signed webhooks retain fulfilment authority.

Existing rows remain version 1 with their original hosted key/presentation.
Known hosted sessions continue their original validated Stripe URL. A historical
NULL-session authenticated order has no trustworthy tax/request snapshot, so
it explicitly requires support reconciliation; it is never silently recreated
or converted under a new body/key. The legacy public capability-cookie checkout
and its checkout-v1 replay are otherwise unchanged.

The non-secret stripe_publishable_key OpenTofu variable supplies the
STRIPE_PUBLISHABLE_KEY plain-text Worker binding when checkout is enabled.
Empty or wrong-mode keys refuse embedded admission/resume. The activation owner
must verify the public key is from the same Stripe account as the restricted
server key: prefixes prove mode, not account identity. No key was retrieved or
placed during source implementation. This variable is reviewed source wiring;
actual placement needs the admitted configuration owner, never a secret read or
an ad-hoc environment-file edit.

All production asset/document routes run Worker-first, matching local Wrangler.
This keeps the same exact-origin Stripe CSP on initial loads and SPA navigation.
There is no wildcard or unsafe-eval permission, and console framing stays denied.
The synthetic browser proof checks this policy with an intercepted Stripe.js
boundary, not a real Stripe iframe. Real sandbox acceptance must verify the
configured payment methods under that production policy before activation;
if another exact origin is required it needs a reviewed change, not a wildcard.

Defaults remain closed; prices/grants/GST rules and credit top-ups/portal scope
are unchanged. Before activation: independent review, required exact-head CI,
a separate authorized deployment cut and migration, matching public-key placement,
and real sandbox proof (fully waived no-card, test card/3DS, delayed/failure,
webhook replay and reload). No sandbox key was admitted for this source task.
Synthetic provider fixtures are not real sandbox proof. Draft prices are not
released by this change. Charged live proof, paid add-ons and live settings
require their separate explicit authority; do not resume held #1265/#1166 cuts.

## One hosted sandbox order with a real VPS

This opt-in test costs real infrastructure money. Leave the shared order cut and all live Stripe credentials unchanged.

1. Record the release and the permitted owner, account, Personal price and fresh UUIDv4 in the private deployment journal. Verify the installed candidate, empty shared plans and applied Console version. Set the runner's reviewed `platform_order_candidate` to that account, order UUID and candidate commit. Keep it until deletion completes.
2. Register a Stripe sandbox HTTPS destination for `invoice.paid` at `/webhooks/stripe?sandbox=1` on the Console origin. Use a Stripe version with invoice parent subscription details. After Staff approval use the direct hardware operator command `sudo -n /usr/local/sbin/place-key <slot> --private-terminal` with the fixed `sandbox-checkout`, `sandbox-webhook`, `sandbox-read` and `sandbox-cancel` slots. Confirm subscriptions write is available for cancellation. Never use a CLI signing secret.
3. Set Console `sandbox_order` with the same `account` and `order`, the SHA-256 hex digest of the trimmed lowercase owner email as `buyer` and the sandbox monthly AUD 865 Personal price ID as `price`. Verify the separate bindings and normal live checkout before choosing **Personal sandbox test** as that owner. Stop if Stripe shows live mode. Save the returned order ID, session, subscription and new box ID privately.
4. Follow the normal runner to stage 9. Check the stage 8 restore receipt, the running sandbox image, available tools, isolation and OpenClaw update settings. Delete only that new box through the platform. Verify the last backup, canceled test subscription, empty box resource plan, removal from the Console and retained backups per policy.
5. Remove both opt-ins by reviewed deployment, retire the destination and dedicated keys, verify the offer is gone and record the receipts. On failure retain the binding for recovery and reconcile the original order before retrying.

### Target 2 prepaid credit store (#814)

For the single approved cmanat payment-mode sandbox trial, use the dedicated
gateway owner before enabling the checkout offer. No subscription, production
credit pack, alternate account or agent backup is part of this database job.

1. Reserve the buyer and unused order UUIDs privately. Verify the full role
   receipt, active source, green main checks, clean Console plan, single active
   Worker version and absence of all other trial bindings. Coordinate the
   attended window with Gateway Deploy. Use the native workstation and fresh
   Staff approval for each action. Only the approved operator runs these jobs.
2. Use the installed `platform-role-direct payg-store-prepare SHA
   payg-store-prepare-814 ORDER BUYER`. Check the account and identifiers on
   the approval prompt. The private journal pins this pair before the first
   provider write. Use only the returned database ID as PAYG_TEST_DB for that
   order. Verify the actual deployment and matching runner separately before
   checkout. CHECKOUT_DB remains the normal order store.
3. After the trial, reconcile payment, usage, server removal and grant. Keep
   the ledger and receipts. Disconnect all test bindings and verify the
   deployed Worker. Use `platform-role-direct payg-store-retire SHA
   payg-store-retire-814 ORDER BUYER` only with the same pair. An empty store
   can be retired after disconnection. A nonempty store requires a matching
   settled trial. A failed or incomplete payment requires separate review.
4. For an interrupted job, inspect the fixed journal with `platform-role-direct
   status JOURNAL`. Reconcile only the same operation with fresh approval.
   A missing creation receipt blocks automatic adoption and another create.
   After a deletion claim, retries only verify absence. Incomplete inventory
   or more than 100 databases requires separate confirmation. Preserve the
   private journal even after closure. Never rerun the order to repair cleanup.

Neither operation launches an agent. Keep checkout off until the separate
wallet, automatic cleanup, provider and deployment checks pass.
