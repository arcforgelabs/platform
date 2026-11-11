# Billing Tool Gap Review & Design — Multi-Org AP / Billing (and future Payroll + Super)

`status:` review draft   `date:` 2026-06-10   `author:` accounting-systems architecture review (read-only analysis)

> **Superseded in part (2026-10-06):** the multi-business design this review builds on (a
> business registry, per-business token stores, prefixed MCP tools) has been removed. The
> connector now holds **one Xero connection per installation** and acts only on its pinned
> organisation; another organisation runs its own installation. Read §2.2, §4.1, §4.5 and the
> phase-0/phase-4 rows below as history. The AP, attachments and payroll analysis still stands.

Scope: evolve the Arc Forge Xero connector (`extensions/xero/connector/`) into a robust multi-organisation
accounts-payable / billing tool, with a foreseeable payroll + super module. Evaluated against the
owner's 7 requirements and verified against current Xero platform documentation (access dates and
verification method in §8). No code was changed for this review.

---

## 1. Executive summary

1. **Current state:** the connector is a mature *reconciliation* engine (PKCE auth, encrypted
   token stores, rate governors, dry-run/preflight/apply-ledger safety, CDP BankRec finalizer,
   multi-business token isolation) sitting on top of an essentially **unused AP layer** — the live
   books have 1 bill ever (ATO $95, `HasAttachments=false`), 0 credit notes, 0 repeating bills,
   and **zero attachments anywhere**; everything is bank-first spend-money coding at reconcile time.
2. **Headline gap A — evidence:** every attachment *primitive* already exists
   (`xero evidence attachments` covers 9 object kinds incl. bill and bank-transaction; scopes
   already granted) but there is no compliance sweep, no backfill workflow, and the
   `attach_before_authorise` convention in finance-rules is **declared but not enforced** anywhere.
3. **Headline gap B — profile injection is auth-only:** the profile registry isolates token/rate
   state per business, but **finance rules, snapshots, the audit ledger, and the operation lock
   all default to the shared legacy root for every business** (`xero_finance_rules.py:22-24`,
   `xero_operation_lock.py:16` are not in `BUSINESS_FIELDS`). Today a second connected organisation
   would silently share Arc Forge's mappings, dedup snapshots, and apply ledger. The business profile
   (taxonomy, COA conventions, tax-code policy from the `accounting` skill) is not wired into the
   connector at all.
4. **Headline gap C — bill lifecycle exists as primitives, not as a workflow:** `documents create
   bill` / `documents update --status AUTHORISED` / `prework create payment|batch-payment` all
   work, dry-run-first, but nothing computes due dates from terms, gates approval on policy or
   evidence, or runs an AP review loop (aged payables → schedule → pay → reconcile).
5. **Recommended shape:** keep the existing safety chassis (dry-run → preflight report → apply →
   ledger, operation lock, rate governor, CDP-only-for-UI-gaps) and add three layers on top:
   a per-org **Profile Pack** (machine-readable COA/terms/tax policy compiled from the
   accounting-skill company profile), an **attachments-everywhere subsystem** (audit sweep +
   manifest backfill + authorise gate), and a **bill lifecycle workflow** (ingest → draft →
   attach → approve → record payment → reconcile). Payroll/super ships later as a
   **prepare-and-verify** module — super *payment execution* via API is not possible and must not
   be promised (§5).

---

## 2. Current capabilities worth reusing (be specific)

### 2.1 Core plumbing — `xero_core.py` (3,309 lines)
- **Auth/tenant:** OAuth Code+PKCE, encrypted token store with rotation (`TokenStore`),
  `auth token` bridge for the patched official MCP, tenant list/use. Default scopes already
  include `accounting.attachments[.read]` (`DEFAULT_SCOPE`, line 206) — **no new consent needed
  for the attachments work**. No payroll scopes yet (needed later, §5).
- **Rate governance:** shared cross-process budget (`rate-limit-shared.json`), CLI governor,
  DayLimit circuit breaker + explicit unblock, header observation. Reused as-is for batch
  attachment/payment operations.
- **Evidence helpers (the attachment primitives):** `EVIDENCE_OBJECT_KINDS` (line 96) allowlists
  invoice, bill, credit-note, quote, contact, bank-transaction, bank-transfer, manual-journal,
  purchase-order. `command_evidence_attachments_upload/download/list` and
  `command_evidence_history_get/add_note` already build the correct
  `{Endpoint}/{Guid}/Attachments/{FileName}` requests with MIME detection.
- **Document writes:** `documents create|update|action` for invoice/bill/quote/credit-note —
  dry-run by default, `--apply` requires `--preflight-report` matched by payload fingerprint
  (`validate_mutation_preflight`, line 2218), apply events recorded to the audit ledger.
  Bills default `Type: ACCPAY` (`DOCUMENT_KINDS`).
- **Payment writes:** `prework create payment|batch-payment|bank-transaction|bank-transfer|manual-journal`
  with the same preflight/apply-ledger discipline (`PREWORK_KINDS`).
- **Reference/master data:** `reference upsert contact|item|account|tracking-category|tracking-option`;
  `snapshots fetch` for accounts/contacts/items/tax-rates/tracking-categories;
  `audit check-live` targeted reads; `reports get aged-payables` already exists.

### 2.2 Profiles — the profile registry module (the multi-org spine, since removed)
Registry file → per-business token store + rate stores via env overlay
(`Profile.env()`), legacy zero-config default, aggregator prefixing rule
(`assign_prefixes`: ≥2 businesses ⇒ every tool prefixed, no bare ambiguous names). Two live
backends existed at the time: `mcp__xero__arcforge__*` and `mcp__xero__<second-org>__*`.
**Reuse and extend** — this is the right isolation model; it just isolates too few fields (§3, §4.1).

### 2.3 Finance rules — `xero_finance_rules.py`
Rule file (parsers, alias/regex mappings for account/tax/item/contact, dedup match-fields per
object type, conventions incl. `document_defaults` = DRAFT-first, `review_required`,
`evidence.attach_before_authorise`, `evidence.history_note_on_apply`), dry-run report builder with
duplicate blocks, mapping suggestions, convention review issues, bounded `batch_plan`, and the
redacted append-only apply ledger. **This is the natural compilation target for per-org profile
packs** — the schema already holds most of what requirement 4 needs, minus terms/approval policy.

### 2.4 Reconciliation engine — `xero_reconciliation.py` + CDP companion
Capture-lines (modern markup parser), dry-run matching, explicit-plan apply with per-line guards,
`--apply-batch` (cap 25), `verify` subcommand (queue/balance/badge assertions), engine watchdog,
redaction. The 2026-06-10 session proved the full loop live (Wise fully reconciled). **AP payments
will reuse this unchanged** to clear statement lines after a recorded payment.

### 2.5 MCP surfaces
- `xero_mcp_local.py`: patched official `@xeroapi/xero-mcp-server` with the rate-governor proxy
  installed across `accountingApi`, `payrollAuApi/NzApi/UkApi`, `filesApi`, etc., plus a
  `mutation_safety` inventory pointing agents to preflighted local alternatives.
- `xero_workflows_mcp.py`: companion MCP exposing `xero_documents_*`, `xero_prework_create`,
  `xero_reference_upsert`, `xero_audit_*`, `xero_snapshots`, `xero_rules`, `xero_reconcile_cdp`
  per business. **Missing from the catalog: an evidence/attachments tool** — the CLI has it, the
  MCP does not (small, high-value addition).
- `xero_operation_lock.py`: FIFO lease lock for heavy workflows — reuse for backfill batches.

---

## 3. Gap analysis (the 7 requirements)

| # | Requirement | Current state | Gap | Effort |
|---|---|---|---|---|
| 1 | Robust `/xero` billing tool for us **and other orgs** | Profiles registry + 2 live namespaced backends; full dry-run/apply chassis; `xero` skill has ~zero AP/bill-ingestion guidance | Profile = auth paths only; rules/snapshots/audit/lock **shared across orgs** (cross-org contamination risk); no AP workflow layer; no onboarding kit; skill/playbooks don't cover AP | **M** — isolation fix is small; workflow + skill is the bulk |
| 2 | Receipts stapled to **ALL** transactions (backfill + enforce) | Upload/list/download primitives for bill + bank-transaction exist; scopes granted; conventions declare `attach_before_authorise`; live books: **0 attachments**, ATO bill `HasAttachments=false` | No `HasAttachments=false` compliance sweep; no manifest-driven backfill; convention not enforced on authorise; no MCP evidence tool; no evidence-inbox convention for source docs | **S/M** — primitives done; Arc Forge backfill is ~50 objects (trivial API budget) |
| 3 | Proper supplier invoicing (ACCPAY, terms/due dates, aged payables, approval) | `documents create bill` (ACCPAY, DueDate passthrough), `documents update --status` for DRAFT→SUBMITTED→AUTHORISED, `reports get aged-payables`, dedup on reference+contact+total | No terms→DueDate computation (API does **not** default from contact terms — verified §8.2); no approval policy (who/threshold); no AP review loop; 1 bill ever entered — the *practice* doesn't exist | **M** |
| 4 | Inject business profile, COA, conventions per org | finance-rules schema fits; accounting skill has taxonomy + `templates/company-profile.md`; live worked example `arc-forge-finances/accounting/profiles/arc-forge.md` | No link between business registry ↔ accounting profile ↔ finance rules; rules file is global; no COA/tax validation against live org; supplier→account→tax map lives in prose (profile §5), not machine-readable | **M** — mostly schema + compile/validate tooling |
| 5 | Business-type + location compliance coupling | Accounting skill: AU GST/BAS/PSI refs with verify-URLs; profile carries country/entity/size axes; hard rules (frozen periods) in `reconciliation-gotchas.md` | Connector knows nothing of jurisdiction: no tax-type validation table per country, no BAS-period lock guard in preflight, no compliance-calendar surfacing per org | **M** — AU first; the taxonomy makes other countries additive |
| 6 | Bill entry AND payment — draft **and** execute | Create/approve bill ✔; `prework create payment` + `batch-payment` record payments and mark bills PAID ✔; CDP engine clears the statement line ✔ | **Honesty boundary:** the Accounting API *records* payments; it cannot move money or emit an ABA file (verified §8.3-8.4). "Execute" = record + match the real bank movement; disbursement stays with the owner/bank (or UI batch→ABA). Needs explicit approval gates + payment-authority policy | **S** for the workflow; the money-movement limit is a platform constant |
| 7 | Payroll + super module (future) | Official MCP exposes payroll list/timesheet tools; governor already wraps `payrollAuApi`; AU Payroll API covers employees/leave/pay items/calendars/pay runs/payslips/timesheets/superfund *registration data* | No payroll scopes requested; **no API for super payment execution, auto-super batches, or STP lodgment** (verified §8.5) — clearing-house payment is UI + SMS-code human authorisation; Payday Super (1 Jul 2026) tightens cadence | **L**, and bounded: prepare/verify only (§5) |

---

## 4. Architecture proposal

### 4.1 Per-org isolation hardening (prerequisite, fixes the §3 contamination gap)

Extend `BUSINESS_FIELDS` in the profile registry so the env overlay also pins:

| field | env var (already honoured by the code) | default file |
|---|---|---|
| `finance_rules` | `XERO_FINANCE_RULES` | `finance-rules.json` |
| `snapshot_dir` | `XERO_SNAPSHOT_DIR` | `snapshots/` |
| `audit_dir` | `XERO_AUDIT_DIR` | `audit/` |
| `operation_lock_store` | `ARC_FORGE_XERO_OPERATION_LOCK_STORE` | `operation-lock.json` |

The resolvers already read these env vars (`xero_finance_rules.py:65-77`,
`xero_operation_lock.py:31`), so this is registry/overlay work only — no behavioural change for
the legacy single-business default. Keep shared: OAuth app, token key, app-minute budget
(rationale in the since-removed `multi-business.md`).

### 4.2 Org Profile Pack — the profile/COA/conventions injection layer (req 4, 5)

One directory per org (private repo, e.g. `arc-forge-finances/accounting/orgs/<key>/`), referenced
from the business registry entry (`"profile_pack": "<path>"`):

```
orgs/arcforge/
  company-profile.md      # accounting-skill schema: country / entity / business-type / size,
                          # GST basis, BAS cycle, PSI posture — the human/agent compliance surface
  ap-policy.json          # machine-readable AP policy (NEW schema):
                          #   payment_terms: default + per-supplier {type: DAYSAFTERBILLDATE|OFMONTH, days}
                          #   approval: {auto_approve_below: 100, approver: "samuel", require_attachment: true}
                          #   tax_defaults: by supplier-country class (AU→INPUT, overseas-SaaS→EXEMPTEXPENSES, …)
                          #   frozen_before: "2026-01-01"   # BAS-lodged lock guard
  finance-rules.json      # existing schema — supplier→contact/account/tax mappings, dedup, conventions
```

How injection works at runtime:

1. **Contact resolution:** bank/source supplier text → `finance-rules` alias/regex mappings →
   exact `ContactID` from the org's contacts snapshot (never raw payee text — the duplicate-contact
   gotcha is already documented in the accounting skill).
2. **Account + tax coding:** mapping target carries `AccountCode` + `TaxType`; `ap-policy.json`
   tax_defaults backstop unmapped suppliers by country class; preflight validates both against the
   org's live `accounts`/`tax-rates` snapshots (`xero org validate` — new command) so a pack can
   never reference a code the org doesn't have (e.g. Arc Forge 485/INPUT vs EXEMPTEXPENSES split).
3. **Due-date terms:** because the API does not default DueDate from contact terms (§8.2), the
   tool computes `DueDate = f(BillDate, terms)` from ap-policy (per-supplier override → org
   default → 14 days) and writes it explicitly on every bill. Optionally also push terms to the
   Contact record (`PaymentTerms` is settable via Contacts endpoint) so UI-entered bills behave too.
4. **Compliance coupling:** `company-profile.md` front-matter (country, entity, GST basis,
   BAS cycle) selects a per-country validation module. AU module v1: legal tax-type set
   (OUTPUT/INPUT/EXEMPTEXPENSES/BASEXCLUDED…), frozen-period guard (refuse writes dated before
   `frozen_before` unless `--confirm-frozen-period` — promotes the reconciliation-gotchas hard
   rule into preflight), BAS-quarter awareness for "attach tax invoices before BAS" nags, PSI
   revenue-split check (warn if consulting revenue is landing in the SaaS account). Other
   jurisdictions are additive modules — the accounting skill's taxonomy already structures this.
5. **Sync discipline:** profile pack is truth in the private repo; `xero org sync-profile`
   compiles/validates and records a content hash in dry-run reports so an apply is traceable to a
   profile version.

### 4.3 Attachments-everywhere subsystem (req 2)

**Audit (read-only, shippable first):** new `xero evidence audit` — pages
`Invoices?where=Type=="ACCPAY"` and `BankTransactions` (both return `HasAttachments`), emits a
per-org compliance report: object id/type/date/contact/amount/`HasAttachments`, split into
current-quarter (must fix before BAS) vs frozen periods (attach for records; never re-code).
Arc Forge today: ~50 objects total — a single-digit-minute sweep well inside budget.

**Backfill:** evidence inbox per org (`orgs/<key>/evidence/inbox/`) + a manifest
(`{file, kind, object_id|match:{date,amount,contact}, note}`). New `xero evidence attach-batch
--manifest` (CLI + MCP tool): dry-run validates 10 MB/file and ≤10 attachments/object (§8.1),
resolves `match` entries against snapshots/targeted reads, then apply uploads + adds a history
note (`history_note_on_apply` convention) + writes apply-ledger events. Operation lock held for
the batch; 2 calls/object (upload + note) ⇒ even a 1,000-object org fits a day budget.
Known immediate worklist from the live profile: Google One, Squarespace, Xero, Stripe-fee tax
invoices + the ATO $95 bill PDF.

**Enforce:** (a) add `missing_attachment` to `SUPPORTED_REVIEW_RULES` and surface it in
`audit dry-run`; (b) make `documents update --status AUTHORISED` check
`conventions.evidence.attach_before_authorise` and refuse when the live object has
`HasAttachments=false` (override: `--confirm-without-evidence`, recorded in the ledger);
(c) weekly `evidence audit` in the org's review cadence so reconcile-time spend-money creates
get evidence stapled the same week. Note: attachments can be added to bank transactions **after**
they are reconciled — the no-update-when-reconciled API rule does not block the Attachments
endpoint (it is a separate sub-resource); flagged for live confirmation in §7.

### 4.4 Bill lifecycle — draft → approve → pay (req 3, 6)

Reuses the existing safety chassis end-to-end; new code is orchestration + policy, not new
mutation paths:

```
source doc (PDF/email/manifest)
  → candidate payload (contact/account/tax via profile pack; DueDate computed from terms)
  → xero audit dry-run            (dedup: reference+contact+total vs snapshots; convention review)
  → xero documents create bill    (DRAFT; --apply gated on preflight report)        [API]
  → xero evidence attachments upload + history note                                  [API]
  → approval gate                 (ap-policy: auto below threshold, else named human approves)
  → xero documents update --status AUTHORISED   (blocked if HasAttachments=false)    [API]
  → payment scheduling            (PlannedPaymentDate; aged-payables review loop)    [API]
  → money actually moves          (owner pays from bank, or UI batch → ABA download) [HUMAN/UI]
  → xero prework create payment | batch-payment  (records payment; bill → PAID)      [API]
  → CDP reconcile companion matches the statement line to the payment               [CDP]
  → xero-reconcile verify         (queue 0 / balanced)                               [CDP]
```

Design rules:
- **DRAFT-first always** (already the convention default). SUBMITTED is used when the approver is
  not the operator — it maps cleanly onto Xero's own approval semantics.
- **Batch payments** when several bills are paid as one bank movement (one statement line ↔ one
  `BatchPayment`); constraints honoured in preflight: base currency only, no ACCREC/ACCPAY mixing,
  no credit notes/prepayments/overpayments (§8.4). Multi-currency suppliers (Wise USD) fall back
  to single payments + FX treatment per the accounting skill.
- **Payment execution honesty:** the tool *records and verifies*; it never initiates bank
  transfers. The recorded-payment → statement-line match is the proof the real payment happened —
  a recorded payment with no matching statement line within N days is an automatic alert.
- **Idempotency:** the Accounting API supports an `idempotencyKey` parameter (present throughout
  the OpenAPI spec); the connector doesn't send it yet. Add it to `documents`/`prework` applies —
  cheap insurance for retried batches.

### 4.5 Multi-tenant design (req 1)

Unchanged foundations: per-business token stores (no shared active-tenant pointer), mandatory
tool-name prefixing with ≥2 businesses (`arcforge__…`, `<second-org>__…`), shared OAuth app
and app-minute budget. Additions: per-business isolation of rules/snapshots/audit/lock (§4.1),
profile-pack pointer in the registry, and `xero org onboard` (profiles add → auth login →
snapshots fetch → pack scaffold from the accounting skill's `templates/company-profile.md` →
validate). The onboarding kit *is* requirement 1's "other organisations" story: a new org is a
registry entry + OAuth consent + a filled profile pack, nothing else.

### 4.6 API vs CDP/UI boundary for AP (extends `api-vs-cdp-map.md`)

| Action | Lane |
|---|---|
| Contacts, bills (create/update/authorise/void), credit notes, payments, batch payments, attachments, history notes, aged payables, snapshots | **API** (deterministic, preflighted) |
| Statement-line clearing after payment | **CDP companion** (existing engine) |
| Bills email-address config, emailing a PDF to the org's bills inbox, Hubdoc fetch/extract | **UI/email lane** — no API control (§8.6); document as an *input* channel: drafts it creates are picked up by the API workflow at the dedup/coding step |
| ABA batch file download, direct bank payments, payment-services config | **UI/human** — never automated |
| Auto-super registration, batch submission, SMS authorisation | **UI/human only** — explicitly out of automation scope (§5) |

---## 5. Payroll + super module (future) — honest feasibility

**API-feasible (AU Payroll API, verified against the OpenAPI spec §8.5):** Employees (CRUD),
Leave applications (+approve/reject), Pay items, Payroll calendars, **Pay runs (create/update)**,
Payslip reads/updates, Timesheets (CRUD + approve), Superfund *registration records*
(`Superfunds`, `SuperfundProducts` — fund details, not money), Settings. The official MCP already
exposes payroll/timesheet tools in both live namespaces and the governor already wraps
`payrollAuApi`. New OAuth scopes (`payroll.employees`, `payroll.payruns`, `payroll.timesheets`,
`payroll.settings`) would be required — the current `DEFAULT_SCOPE` has none.
*Caveat to verify before relying on the official MCP tools for AU:* the upstream
`@xeroapi/xero-mcp-server` payroll tools may bind to NZ/UK payroll APIs, not AU — confirm with
`xero-mcp-local surface` + source inspection before Phase 5.

**NOT API-feasible — do not design around it:**
- **Super payment execution / clearing house:** there is **no endpoint** for creating, submitting,
  or approving auto-super batches. Xero's auto super flow is UI-only: register in the org, create
  the batch in Payroll → Superannuation, and a **nominated human authoriser approves with an SMS
  code** (24 h validity); funds are then debited and distributed via Xero's clearing-house partner
  (SuperChoice; 4–7 business days to funds). Automating the SMS step would violate the connector's
  existing no-MFA-automation policy and almost certainly Xero's terms. Plan-tier prerequisite for
  auto super: verify on the org's AU plan.
- **STP lodgment:** no public lodgment endpoint; STP filing happens when the pay run is filed in
  Xero. The API can *prepare* the pay run; a human files it.

**Recommended boundary — "prepare, remind, verify":**
1. *Prepare:* timesheets → draft pay run via API, profile-pack-driven pay items, preflight +
   approval gate identical to bills.
2. *Human executes:* files the pay run (STP) and authorises the super batch in the UI.
3. *Verify:* API reads payslips/super lines, reconciles the wage + super bank movements via the
   CDP companion, and checks SG accrued vs batches submitted per period.
4. *Compliance calendar:* **Payday Super starts 1 Jul 2026** (next month) — SG payable each
   payday, not quarterly. Any org hiring after that date needs the per-payday loop from day one;
   the module's reminders/verification must be payday-cadence, which makes the prepare/verify
   design *more* valuable, not less (the human bottleneck is one SMS approval per pay run).
5. Sole-trader orgs (Arc Forge today): module dormant — no SG to self, no STP. Trigger = first hire.

---

## 6. Phased roadmap (each phase shippable)

| Phase | Deliverable | Depends on | Why this order |
|---|---|---|---|
| **0. Isolation + packs** (S) | `BUSINESS_FIELDS` extension (rules/snapshots/audit/lock per business); registry `profile_pack` pointer; `xero org sync-profile`/`validate`; Arc Forge pack compiled from `arc-forge-finances/accounting/profiles/arc-forge.md` (its §5 supplier/COA table is already the seed data); minimal pack for a second organisation | — | Everything downstream injects per-org policy; today's shared-rules state is a live cross-org risk with 2 connected orgs |
| **1. Attachments compliance** (S/M) — *early win* | `xero evidence audit` sweep + report; manifest `attach-batch` (CLI + new MCP tool); `missing_attachment` review rule; authorise gate on `attach_before_authorise`; Arc Forge backfill executed (incl. the 4 pre-BAS tax invoices + ATO bill PDF) | 0 (per-org audit dirs) | Req 2 is the owner's most concrete deliverable; primitives exist; fixes a live BAS-evidence obligation |
| **2. Bill lifecycle v1** (M) — *early win* | Terms→DueDate computation; approval policy gate; lifecycle orchestration (§4.4) over existing `documents`/`prework`; aged-payables review loop; recorded-payment↔statement-line alerting; idempotency keys; `/xero` skill + `workflow-playbooks.md` AP sections | 0; 1 for the authorise gate | Req 3+6 core; converts Arc Forge from bank-first to bill-first where bills are warranted |
| **3. Ingestion + batch pay** (M) | Source-doc → candidate-payload parsing (local PDF/email extraction into the manifest/payload shape); bills-email + Hubdoc documented as UI input lanes feeding the dedup step; batch-payment workflow incl. one-statement-line matching via CDP | 2 | Volume features; useless before the lifecycle exists |
| **4. Multi-org onboarding kit** (S/M) | `xero org onboard` end-to-end; a second organisation as the first full external org (profile pack, attachments audit, AP policy); per-country module interface documented | 0–2 | Req 1 generalisation proof on a real second org |
| **5. Payroll/super (prepare+verify)** (L) | Payroll scopes; timesheet→draft-pay-run prep; payslip/SG verification; payday-super calendar + reminders; explicit UI-handoff docs for STP filing + super SMS authorisation | 0, 2; an org with employees; plan-tier check; AU-binding check on official MCP payroll tools | Req 7; bounded by the platform constraints in §5 |

---

## 7. Risks & open questions

**Needs the registered tax/BAS agent (not the tool):** GST basis election (Xero=ACCRUALS,
cash recommended — open in profile §3); PSI self-assessment before FY-end; any change touching
lodged BAS periods. The tool must keep flagging these, never resolve them.

**Xero plan/feature prerequisites (verify per org before promising features):**
- Lower AU plans (e.g. Ignite-tier) cap the number of bills/invoices per month — an org on a
  starter plan may not support a bill-first workflow at volume. *(Unverified detail — check the
  org's subscription before Phase 2 rollout to a new org.)*
- Auto super availability/authoriser requirements depend on the AU payroll plan. *(Verify at
  Phase 5.)*
- The Arc Forge OAuth app's developer tier sets the 5,000 vs 1,000/day budget (`limits.md`).

**Security / payment authority:**
- The agent must never hold money-movement authority: no bank credentials, no ABA upload, no SMS
  codes, no payment-service config. "Execute payment" is strictly ledger-side; enforce in docs,
  tool descriptions, and by *not building* CDP flows for banking screens.
- Approval gates: `ap-policy.json` approver + threshold is policy, but the hard control remains
  the existing preflight-report requirement and the apply ledger. Consider requiring
  `--approved-by <name>` on `documents update --status AUTHORISED` so the ledger records human
  authority per bill.
- Profile packs hold business-sensitive data → private repo only (pattern already established by
  `arc-forge-finances`); the tools repo ships templates only.

**Platform claims I could NOT fully verify (flagged honestly):**
- Supported attachment **file types** — not documented on the attachments page; only filename
  character restrictions are. Assume common types; validate per-file on upload errors.
- Whether the Attachments endpoint accepts uploads on **reconciled** bank transactions (expected
  yes — separate sub-resource from the blocked PUT/POST on the transaction itself) — confirm with
  one live upload before building the backfill on that assumption.
- Whether **BatchPayments** created via API appear in the UI batch list ready for ABA download
  (expected yes for AU base-currency batches; the docs don't state it) — confirm live.
- Official MCP payroll tools' **region binding** (NZ vs AU) — inspect before Phase 5.
- Lower-plan **bill quotas** (exact numbers per current AU pricing) — check per org.
- Org **lock dates** (`PeriodLockDate`) readability via the Organisation endpoint for the
  frozen-period guard — likely available; confirm field presence on a live read.

**Operational:**
- Attachment backfill consumes 2+ calls/object — trivial for Arc Forge, but the manifest tool must
  emit a `batch_plan` (existing pattern) for larger orgs and hold the operation lock.
- Two orgs already share the app-minute budget by design; heavy backfills on one org can starve
  the other — schedule under the lock and off-peak.
- The bills-email/Hubdoc lane produces DRAFT bills the API workflow didn't create — the dedup
  sweep in Phase 2 must treat externally created drafts as first-class candidates, not duplicates.

---

## 8. Verified platform claims (sources + access dates)

All developer.xero.com pages are JS-rendered and block direct fetch; content was read via a
text-rendering proxy of the official URLs and cross-checked against Xero's official OpenAPI specs
(`github.com/XeroAPI/Xero-OpenAPI`, `xero_accounting.yaml` + `xero-payroll-au.yaml`, fetched
2026-06-10). Repo `docs/limits.md` rate-limit values were independently verified 2026-06-07.

1. **Attachments** — accessed 2026-06-10,
   <https://developer.xero.com/documentation/api/accounting/attachments>:
   10 MB max per file; **max 10 attachments per document**; supported objects: Invoices (covers
   ACCPAY bills), Receipts, Credit Notes, Repeating Invoices, Bank Transactions, Bank Transfers,
   Contacts, Accounts, Manual Journals, Purchase Orders, Quotes (endpoint list confirmed in
   `xero_accounting.yaml`); upload via POST/PUT `…/{Guid}/Attachments/{FileName}`;
   `IncludeOnline=true` only for ACCREC invoices + credit notes; filename character restrictions
   apply. Scopes: `accounting.attachments[.read]` (already in `DEFAULT_SCOPE`).
2. **Bills (ACCPAY) lifecycle** — accessed 2026-06-10,
   <https://developer.xero.com/documentation/api/accounting/invoices>:
   statuses DRAFT → SUBMITTED/AUTHORISED/DELETED; SUBMITTED → AUTHORISED/DRAFT/DELETED;
   AUTHORISED → VOIDED; PAID is system-set on full payment. `DueDate` is an optional caller-set
   field — **no documented API defaulting from contact payment terms** (compute it client-side).
   `PlannedPaymentDate` supported on bills. Paid bills allow only limited field updates
   (Reference, DueDate, InvoiceNumber, Contact, line descriptions, account codes, tracking,
   PlannedPaymentDate). Minimum AUTHORISED ACCPAY: Type + Contact + ≥1 line with Description and
   UnitAmount or ItemCode.
3. **Payments** — <https://developer.xero.com/documentation/api/accounting/payments> (accessed
   2026-06-10): records payments against invoices/bills/credit notes (fully applied ⇒ PAID);
   removal via status DELETED. The Accounting API **does not initiate bank transfers** anywhere.
4. **Batch payments** — accessed 2026-06-10,
   <https://developer.xero.com/documentation/api/accounting/batchpayments>:
   PUT/POST creates an AUTHORISED batch bundling multiple bills to match one statement line;
   base currency only; cannot mix ACCREC+ACCPAY; cannot include credit notes/prepayments/
   overpayments; delete via status DELETED. **No ABA generation or money movement via API** —
   ABA download is the Xero UI "Pay multiple bills" flow
   (<https://central.xero.com/s/article/Pay-multiple-bills-AU>).
5. **AU Payroll + super** — `xero-payroll-au.yaml` (fetched 2026-06-10) endpoint inventory:
   Employees, LeaveApplications(+approve/reject), PayItems, PayrollCalendars, PayRuns, Payslip,
   Settings, Superfunds, SuperfundProducts, Timesheets — **nothing for super payments, auto-super
   batches, or STP lodgment**. Auto super process (UI-only, SMS-code authorisation by nominated
   authoriser, SuperChoice clearing house, 4–7 business days):
   <https://central.xero.com/s/article/Process-superannuation-payments> (accessed 2026-06-10).
   Payday Super from 1 Jul 2026: <https://www.xero.com/au/campaign/payday-super-faqs/> and the
   accounting skill's `australia-key-dates.md` (verify transition details at ato.gov.au).
6. **Bill ingestion** — accessed 2026-06-10: each org has a unique **email-to-bills** address
   creating DRAFT bills from attachments — UI/email feature, no API control
   (<https://central.xero.com/s/article/Upload-or-email-documents-into-Hubdoc>, Xero Central
   "email bills" articles). **Hubdoc has no public API** (no developer documentation exists;
   integration is product-to-product only).
7. **Rate limits** — 60/min/tenant, 5,000/day (Core tier; 1,000 Starter), 5 concurrent,
   10,000/min app-wide: <https://developer.xero.com/faq/limits> (repo verification 2026-06-07,
   `docs/limits.md`); governs backfill/batch sizing in §4.3-4.4.
