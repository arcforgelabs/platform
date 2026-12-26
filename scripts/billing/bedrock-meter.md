# Shared Bedrock reconciliation

Use one trusted writer for a persistent database. Bind each meter to an
authenticated account from the router policy. Supply its customer, contract,
allowed prepaid commit IDs, rate card, product, metric, currency conversion
and scoped Metronome transport through the server. Never accept these values
from a user message or browser. Each customer and contract can belong to only
one payer. A remapping requires separate operator review.

Reserve before dispatch. The maximum reduces available credit until replaced
by the rated receipt. Release only when dispatch provably never happened.
An ambiguous outcome stays held. Record the verified token counts, model
and router cost, then flush asynchronously. A retry must reuse the original
transaction ID. The writer distinguishes ingestion from reflection. It
matches the original event, customer, metric, amount, invoice usage, applied
credit and remaining prepaid balance before clearing the outstanding amount.

The current reconciler covers a single open draft per contract. If another
charge, a credit adjustment or a closed invoice prevents an exact match,
investigate the pending receipt and account history. Never clear it based
on elapsed time. The charge uses configured token prices. Supplier invoice
reconciliation is separate. The existing OpenAI daily reconciler is unchanged.

## More than one provider

The meter holds one cap and one balance per payer across every provider.
Pass `routes`, a list of `{ model, pricing, ratedUsage }`. The first route is
the default and must stay Bedrock, because older rows have no model. The model
is fixed when the money is held. A receipt cannot change it.

| Part | Shared | Per provider |
| --- | --- | --- |
| Hold, settle, send, reconcile | `bedrock-meter.mjs` | none |
| Token price maths | `../clawrouter/token-rates.mjs` | rates and limits |
| Router event check | `nativePart` | provider and model names |
| Reply check | none | `wirePart` or `responsesWirePart` |
| Supplier comparison | `supplier-check.mjs` | `supplierRecords` reader |

`../clawrouter/cloudflare-ember.mjs` describes Muse Ember 1.1 on Cloudflare AI
Gateway. It is tested with fake replies only. No router uses it yet. These
points need a live check before it carries traffic:

- The gateway has Zero Data Retention on, and no stored Meta key. A stored key
  bypasses Unified Billing and Zero Data Retention.
- The `cf-aig-log-id` reply header matches the ID in the gateway log list.
- The log's `tokens_in` includes cached tokens, as the reply's count does.
- The log's provider and model names match `supplierRecords`.

Cloudflare calls the logged cost an estimate. Use the log to compare tokens for
each request. Use the invoice for the final cost. Do not add the 5% credit
purchase fee to a token price.

## Local verification

Run `node --test scripts/billing/*.test.mjs scripts/agent-lab/native-receipt.test.mjs` for isolated checks.
## Native lab connector

The private lab build applies ../clawrouter/native-meter.patch to v0.6.0.
The hosted build and release pin stay unchanged. The binding belongs only
on a private router that replaces inbound request IDs and authenticates
the payer. The Worker passes selected usage fields to METRONOME_WRITER
after ledger ingestion, on both queue delivery and direct recovery.
Budget jobs keep their existing handling. The writer owns the Metronome
transport. No Worker event carries prompts or provider credentials to it.

Build the billing service and router together before a coordinated lab
upgrade. The public UI contract stays unchanged. The private reserve call
requests paired=true and requires the same flag back before dispatch.
The private queue call accepts native and wire evidence in either order.
A false queued flag confirms storage of the first half. The second matching
half moves the hold to the existing outbox atomically. Conflicting evidence
fails closed. If either half never arrives, investigate the outstanding
reservation. A crash before durable storage can require manual recovery.
Do not repeat inference to recover billing. Keep the existing one active
request per lab gateway. The writer accepts concurrent reservations.

The North Shore lab writer also checks purchased credit less every Claw
day and every unreleased AI charge under the same SQLite writer lock.
It inserts a day reservation before calling chargeClawDay. A failed send
keeps the row for retry with its original ID. Studio has no Claw day path.
These checks cover the two local spend paths only. Other services must
participate in the same writer before sharing this credit.

For an isolated build use a fresh ClawRouter v0.6.0 checkout with dependencies installed.
Run bash scripts/agent-lab/build-native with its absolute path, then run router.mjs --check-bedrock with the absolute built file
from the Miniflare dependency directory. Append --direct to force queue
failure and --stream to exercise a complete event stream. Both switches
use fake upstream replies and an in-memory billing writer. The standalone
scripts/agent-lab/meter-latency.mjs times disk writes with mocked funding.
