// Flow · Xero sync. An OpenClaw automation script payload: no model, no tokens.
// It reads what changed in Xero through the Xero plugin's xero_changes tool and
// writes it to Flow's book of record with flow_write_work_items. Flow skips a
// record whose hash it already holds, and sends a changed record to its inbox,
// so nothing in Flow is overwritten by a sync.
//
// Create it with:
//   openclaw automations create --every 15m --name "Flow · Xero sync" \
//     --script automations/xero-sync.js --script-tool-budget 200 \
//     --tools "xero_changes,flow_write_work_items" --session isolated --no-deliver
//
// trigger.state holds one cursor per kind and is saved only after a successful
// run, so a failed run is simply repeated. Each run stays inside a call budget.

const KINDS = ["invoices", "bills", "payments", "credit-notes"];
const CALL_BUDGET = 180; // the job is created with --script-tool-budget 200 (the cap)
const prior = (typeof trigger !== "undefined" && trigger && trigger.state) || {};
const cursors = { ...(prior.cursors || {}) };
const pending = { ...(prior.pending || {}) };
let calls = 0;
const totals = { pages: 0, created: 0, unchanged: 0, held: 0 };

const cents = (value) => (value === undefined || value === null || value === "" ? undefined : Math.round(Number(value) * 100));
const state = (value) => String(value || "unknown").toLowerCase().slice(0, 40);
const currency = (value) => (/^[A-Z]{3}$/.test(String(value || "")) ? String(value) : undefined);
const drop = (item) => Object.fromEntries(Object.entries(item).filter(([, v]) => v !== undefined));

function toItem(kind, change) {
  const r = change.record || {};
  const source = { provider: "xero", key: String(change.id), sha256: change.sha256 };
  if (kind === "invoices" || kind === "bills") {
    return drop({ kind: kind === "bills" ? "bill" : "invoice", state: state(r.Status), displayRef: r.InvoiceNumber || undefined,
      currency: currency(r.CurrencyCode), amountCents: cents(r.Total), source });
  }
  if (kind === "payments") {
    return drop({ kind: "payment", state: state(r.Status), displayRef: r.Reference || undefined,
      currency: currency(r.CurrencyCode || (r.Invoice && r.Invoice.CurrencyCode)), amountCents: cents(r.Amount), source });
  }
  return drop({ kind: "credit_note", state: state(r.Status), displayRef: r.CreditNoteNumber || undefined,
    currency: currency(r.CurrencyCode), amountCents: cents(r.Total), source });
}

let stopped = null;
for (const kind of KINDS) {
  // A kind that ran out of budget last time continues from its saved page.
  let page = (pending[kind] && pending[kind].page) || 1;
  const since = (pending[kind] && pending[kind].since) || cursors[kind];
  let newest = (pending[kind] && pending[kind].newest) || cursors[kind];
  for (;;) {
    if (calls + 2 > CALL_BUDGET) { pending[kind] = { page, since, newest }; stopped = "budget"; break; }
    calls++;
    const read = await xero_changes(since ? { kind, since, page } : { kind, page });
    if (!read || read.ok === false || !read.payload) {
      const error = (read && (read.error || read.stderr || (read.payload && read.payload.error))) || "xero_changes failed";
      throw new Error(`Xero read failed for ${kind}: ${String(error).slice(0, 300)}`);
    }
    const body = read.payload;
    totals.pages++;
    if (body.records && body.records.length) {
      calls++;
      const stamp = String(body.newest_updated_at || "none").replace(/\D/g, "");
      const receipt = await flow_write_work_items({
        requestId: `xs-${kind}-${page}-${stamp}`.slice(0, 96),
        items: body.records.map((change) => toItem(kind, change)),
      });
      for (const o of receipt.outcomes || []) totals[o.outcome] = (totals[o.outcome] || 0) + 1;
    }
    if (body.newest_updated_at && (!newest || body.newest_updated_at > newest)) newest = body.newest_updated_at;
    if (!body.next_page) { delete pending[kind]; if (newest) cursors[kind] = newest; break; }
    page = body.next_page;
  }
  if (stopped) break;
}

const line = `Flow · Xero sync: ${totals.pages} pages, ${totals.created} new, ${totals.unchanged} unchanged, ${totals.held} to inbox` +
  (stopped ? "; more next run" : "");
// Quiet when nothing is new: notify only when Flow gained records or inbox items.
return totals.created + totals.held > 0 ? { state: { cursors, pending }, notify: line } : { state: { cursors, pending } };
