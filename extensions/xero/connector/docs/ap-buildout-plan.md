# AP / Bills Best-Practice System — Build-out Plan

> Implementation plan of record for a robust Accounts-Payable / bills system.
> Companion to `billing-tool-gap-review.md` (the design) — this is the **sequenced build**.
> Planned by a Fable architect pass (2026-06-11), verified against the live code by the
> conductor. **Arc Forge is the dogfood / proving ground; a higher-volume organisation is the
> first real-volume rollout; the flows generalise to any organisation.**
> Each installation holds one Xero connection for one organisation; another organisation runs
> its own installation (its own Gateway), never a second connection in ours.

## Decisions locked (do not re-litigate)
1. **Xero is the source of truth for anything it natively owns.** Move *out* of
   `ap-policy.json` and *into* Xero: payment terms → **Contact bill due dates** (+ org
   default); default account/tax per supplier → **Contact purchase defaults**; frozen
   period → **Xero Lock Dates**. Slim `ap-policy.json` to the genuinely non-native policy
   only: **approval thresholds/routing** + **tax-class backstops for unmapped suppliers**.
   Read Xero config via the **snapshot** mechanism (periodic cache) or call-on-demand —
   never a hand-maintained parallel copy.
2. **Ingestion = HYBRID. Do not rebuild OCR.** Let Xero capture: **eInvoicing (Peppol)**
   first (structured, no OCR error), email-in/OCR (Hubdoc/built-in) for the rest. Build an
   **API QA + remediation layer** over the resulting DRAFT ACCPAY bills.
3. **Standout feature:** an **LLM source-document cross-check** — fetch the attached PDF,
   LLM extracts canonical total/lines/invoice-no/supplier, **diff against Xero's draft**,
   flag/auto-correct ("Xero says $X, document says $Y"). LLM sits **outside** the
   connector's trust boundary, producing a schema-validated artifact; the diff/correction
   is deterministic, unit-tested, stdlib-only code. No OCR engine, no API keys in the connector.
4. **Strategy:** maximise eInvoicing coverage to shrink the OCR-error surface toward zero;
   the API-QA layer handles residual scanned/PDF bills.
5. AU context: GST; Arc Forge on **cash basis** (GST input credit on payment, not bill
   date — compatible with bill-first). Flag tax judgement calls "confirm with agent."

## Conductor verification (load-bearing claims, checked in code 2026-06-11)
- `SNAPSHOT_KINDS` (`xero_core.py:58`) has no `organisation` kind yet → Phase 1 adds it. ✓
- `xero_ap_policy.py:32-38` `TERM_TYPES` are commented as mirroring Xero `Contact.PaymentTerms`
  "if pushed there later" — the migration was anticipated by the author. ✓
- `enforce_attach_before_authorise` (`xero_core.py:2923`) and `_guard_document_apply` /
  `extract_validation_errors` (`xero_core.py:3499/3525`) exist — the crosscheck gate clones a
  proven pattern; any multi-record apply must reuse the fail-closed guard. ✓
- AP phases 3-5 merged (`e70dace`) — this builds on a working chassis. ✓

## Phases (sequenced to de-risk)

### Phase 0 — SPIKE: capture-inbox API boundary (XS, read-only, de-risks everything)
Verify with live requests (email-in and Peppol, each on an organisation that uses it):
1. Email-in test PDF → appears via `GET Invoices?where=Status=="DRAFT" AND Type=="ACCPAY"`?
   `HasAttachments`? source PDF fetchable? draft updatable?
2. Peppol eInvoice into a Peppol-registered organisation → same checks; does structured data populate
   InvoiceNumber/lines more completely than OCR?
3. Is the "bills to review" panel a pre-draft state invisible to the Invoices API (⇒ CDP
   assist) or already DRAFT ACCPAY?
4. `GET Organisation` → are `PeriodLockDate`/`EndOfYearLockDate` present (readable)? Confirm
   setting them is UI-only.
5. Contacts: does the **list** endpoint return `PaymentTerms` + `PurchasesDefaultAccountCode`,
   or single-GET only? Does a per-contact purchase **tax** default exist in the public API at
   all, or does tax ride on the account's default tax rate?
6. Org-default bill due date settable via API? (likely UI-only)
- **Output:** verified rows in `docs/api-vs-cdp-map.md`; design notes updated.
- **Done =** every question answered with a live request/response citation.

### Phase 1 — Source-of-truth migration (S, low-risk early win)
- Add `organisation` to `SNAPSHOT_KINDS` (lock dates + GST basis + base currency).
- Refactor `xero_ap_policy.is_frozen` + the draft-bill frozen check + `evidence audit
  --frozen-before` to read the org snapshot's `PeriodLockDate` (fallback: live GET), not a file.
- Push payment terms onto Contacts (ATO/ASIC + org default); make `resolve_terms`
  contact-first (Contact.PaymentTerms → org default → built-in net-14); deprecate the
  `by_supplier` map (load warning).
- Set `PurchasesDefaultAccountCode` on supplier contacts from profile §5.
- Slim `ap-policy.json` → schema v2 (approval + tax_defaults only); loader warns on legacy
  fields, errors later.
- **Lock-date setting waits on the cash-basis agent ratification** (profile §8).
- **Done =** draft-bill DueDate derives from Contact terms; a bill dated in the locked
  period is refused citing the live lock date; `ap-policy.json` v2 holds only approval +
  tax_defaults; `org validate` passes.

### Phase 2 — `ap review-inbox` (M, the QA pipeline) — volume-scale
One QA pass over every DRAFT ACCPAY bill (any source): dedup (supplier+invoice-no+amount+date),
contact routing (finance-rules), coding check vs Contact purchase defaults + tax backstop,
evidence + approval routing. Emits prepared `documents update` remediation payloads through the
existing preflight/ledger chassis (no new mutation path). New pure module `xero_ap_review.py`;
extend dedup `match_fields` + `SUPPORTED_REVIEW_RULES`; MCP surface in `xero_workflows_mcp.py`.

### Phase 3 — `ap crosscheck` (M, the standout)
`fetch` (download attachment + write Xero-canonical worksheet) → `extract` (LLM → schema-
validated extraction, reusing `xero_ingestion.normalise_candidate`) → `diff` (pure
`xero_crosscheck.py`, money tolerance 0.005: total/invoice-no mismatch = BLOCKER; date/supplier
= WARN) → `act` (prepared correction payloads; auto-correct only DRAFT + below auto-approve).
New convention `evidence.crosscheck_before_authorise` enforced by a sibling of
`enforce_attach_before_authorise` (override ledger-recorded). Unit-tested diff classes.

### Phase 4 — eInvoicing maximisation + volume rollout (S code / M ops)
Peppol supplier-outreach worklist (rank by bill volume); the organisation's profile pack via
`org onboard` on its own installation; scheduled cadence (weekly review-inbox + evidence audit +
check-unmatched);
headless `claude -p` crosscheck batching; rate-budget plan under the operation lock; lane-mix
metrics (% Peppol vs OCR vs manual; crosscheck mismatch rate).

## Recommended first slice (Arc Forge proving ground)
**Phase 0 → Phase 1 → a thin Phase 3 (interactive crosscheck on one real bill).**
Phase 2's full QA machinery and Phase 4 are volume-scale — don't build them for Arc Forge's
~5 instant-card suppliers; they earn out at volume.

## Removals / deprecations (not just additions)
- `ap-policy.json` `payment_terms` + `frozen_before` → schema v2 (transitional warnings → removed).
- `evidence audit --frozen-before` → derived from org snapshot.
- `ap ingest-sidecar` **demoted** (not removed) to offline-document fallback; its candidate
  schema is retained as the crosscheck extraction schema.
- Supplier→account/tax duplication (profile §5 / finance-rules / contact defaults): contact
  defaults become primary for AP coding; profile table becomes a pointer; finance-rules
  mappings remain for bank-rec name parsing.

## Risks / agent-confirm
- Lock-date setting deferred to cash-basis ratification; overseas-supplier GST classes; any
  crosscheck "correction" touching GST is flag-only, never auto.
- Spike-gated: review-panel API visibility; PeriodLockDate readability; Contacts list vs GET
  for PaymentTerms; per-contact purchase tax default existence; org-default due-date API.
- Hubdoc has no public API — if an org leans on it, publish-to-Xero stays human/CDP; prefer
  steering volume to Peppol/email-in.
- LLM privacy/cost: supplier PDFs processed locally; extraction artifacts stay in the private
  finances repo (`evidence/` pattern); redaction conventions apply.

## Skill updates this build will need
- **`/xero` skill:** the capture API/CDP boundary (Phase 0 findings), the bill-first +
  reconcile-as-match workflow, eInvoicing notes.
- **`/accounting` skill:** AP best-practice (bill-first; accrual-aware vs cash P&L; cashflow
  needs entered bills; evidence/audit), as a `bookkeeping/` addition.
