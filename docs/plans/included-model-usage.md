# Included model usage — eight-part design

Related: #480, #479, #215, #117. Proposal for Samuel, Ark and Lou; not an
implementation or approval. Design start: issue480 comment6510755160. Shipping
still follows the existing build order: OpenBao, then Customer Gateways as code.
No keys, paid traffic, provider account, new supplier, deployment or spend here.

## Proposed shape and evidence boundary

Arc Forge owns the customer API, plan entitlements, billing and support contract.
Use ClawRouter as the existing provider-neutral execution/policy authority, with a
small product integration beside it. Contribute reusable gaps upstream if its
maintainers agree; keep commercial plans and credit rating in Arc Forge owners.
Do not build a competing router, duplicate budget ledger or permanent fork before
an actual contract gap requires one. OpenRouter is not a proposed provider,
service dependency, benchmark account or customer route.

Current evidence supersedes several old missing rows in issue480:

- Upstream openclaw/clawrouter main6fceb88d4d165ba66281c931b74c3047772a2ef5,
  fetched31October2026UTC, is active, not archived, MIT. Latest published release
  observed v0.5.0 (22October); trunk features below are not assumed released or
  deployed. The Arc Forge fork maina791cbef and private alias proposalPR5 are
  separate evidence. PR5 remains draft12acf24e, not this product's implementation.
- PRODUCT.md describes a provider-neutral model/tool control plane for OpenClaw,
  with policy, grants, budgets and usage. README documents manifest-first provider
  extensions, focused adapters only when necessary, Cloudflare and Docker profiles.
  This is a compatible integration direction, not proof of upstream acceptance.
- Current OpenAI manifests price text-embedding-3-small and large. The old claim
  that embeddings are wholly unpriced is stale. Azure's generic deployment and
  Cohere models still show missing prices in the inspected generated catalog.
- Audio capabilities in that snapshot appear only on the OpenAI provider. Do not
  equate a native proxy endpoint with priced, bounded support for another modality.
- Hard reservations already exist, but NEW policies default to soft budgets.
  Soft mode can fail open, admit unpriced usage and overspend without a strict
  bound under an outage. Included paid usage must explicitly choose reserve.
- Usage and budget authority already exist. Customer-file provisioning, paid-period
  entitlements, financial rating, verified Australian placement and end-to-end
  customer evidence do not follow merely from those features.

Every proposed choice below needs exact-version review and its own implementation
issue after design acceptance. These eight parts do not insert a new #215 gate or
change an accepted deployment sequence. Existing code is reused, not rebuilt.

## 1. Router and API product

| Missing row / option | Proposed choice and proof needed |
|---|---|
| Embeddings: price catalog versus bypass budget | Use manifest-priced models only under reserve; synthetic priced embedding settles once and unknown-price route fails before upstream. Repair catalog/usage gaps upstream, not a second embedding gateway. |
| Speech beyond OpenAI: native proxy versus adapter | Keep unsupported/unpriced modalities off the included plan. Add manifest or focused adapter plus usage/price contract first; no silent unbudgeted proxy. |
| X Forge local models: direct customer reach versus existing broker adapter | Evaluate a narrowly scoped local-model provider through the existing model broker only after host/access design approval. No customer gets workstation credentials or a new inbound route. Label energy/capacity cost separately from provider price. |
| Customer caps: router authority versus external duplicated counter | Reuse reserve policy/principal and provider caps. Add customer-scoped provisioning/period/rate contracts at the owning boundary; verify revocation, concurrency, streaming and retry behavior. |
| Australian usage location: placement hint versus proven residency | A Cloudflare location hint alone is not a contractual Australian boundary. Evaluate the existing self-hosted Docker/workerd profile on approved Australian compute, including persistence/restore; otherwise obtain an acceptable vendor residency contract before claiming compliance. No provider chosen here. |
| Task-success scoring and OpenTelemetry export | Keep evaluation outside financial admission; add a redacted event/export integration alongside the router. Generic event hooks belong upstream where accepted; billing/evaluation adapters remain separate consumers. Presence in an issue is not live export proof. |

The viable paths are (A) integrate with upstream, (B) maintain a small, explicitly
owned fork delta, or (C) build an independent OpenClaw-adjacent product/router.
Recommend A for the execution plane plus our own product API. B is a temporary
option only for reviewed generic gaps with an upstream/removal plan. C requires
new evidence that upstream's vision or interfaces cannot meet the requirements;
a customer billing layer by itself is not that evidence.

OpenClaw Enterprise Budgets/Routers (#107) remains a later comparison against the
same contracts, not a licence to wait indefinitely or assert unseen capabilities.
Source canary50/19 and older architecture artifacts are prior evidence, not a
fresh production acceptance result.

## 2. Provider keys and one-time delivery

Use organisation-owned provider API accounts whose terms permit the intended
customer usage. Do not resell personal browser/OAuth subscription access or assume
a private Codex facade is a general, billable customer provider. The facade's
separate ownership, retention and billing limitations explicitly exclude it here.

The proposed path is approved issuer -> one mint into OpenBao -> existing scoped
router credential owner. No console paste, interim secret copy, env value in Git,
or duplicate API/console secret store. Follow the existing write-only remint and
consumer proof sequence in221;298 remains the inventory owner. Customer files
contain secret references and permitted model/policy identifiers, never values.
Existing provider refresh/revocation owners remain responsible for grant lifecycle.
Current ClawRouter also has a GRANT_CREDENTIALS raw-secret authority in Durable
Objects. It is not an OpenBao reference resolver. Therefore this arrow is a
proposed delivery integration, not a claim that one-mint OpenBao delivery works
unchanged today. Ark must approve the lifetime, residency and recovery boundary
of any necessary runtime projection, or require a qualified reference/ephemeral
delivery adapter. Do not silently create a second permanent source of credential
truth or call two stored copies one store. This remains a Part2 implementation
and acceptance gap, not permission to mint or transfer anything now.

Alternatives are a standing master credential on every Gateway or direct customer
provider accounts. Reject the first. Bring-your-own-key remains the independent
rollback/product choice, not a hidden fallback that bypasses a paid cap.

Gate: synthetic issuer/consumer proves one receipt, narrow policy, interruption
recovery without a second mint, no secret in output/state and rejection after
revocation. Actual mint, delivery, consumer test and retirement of old keys322 each
need their later exact go. A design or mock cannot clear those live gates.

## 3. Customer keys, entitlements, budgets and rate limits

Provision stable customer/policy identity from the customer file117 using the
existing router admin contract and scoped automation. Use distinct customer keys;
changing a caller-supplied customer header must never change authority. A key's
model list, service tiers and provider access intersect its policy, not widen it.
Freeze the policy/version used for each accepted request in its existing receipt.

Set budgetMode=reserve explicitly. Configure zero/unavailable allowance to deny
admission. Keep provider-wide limits separate from tenant/customer limits; no cap
at one scope must imply absence at another. Principal scope can share a budget
across several keys, whereas policy scope is shared by its policy: do not assume
one key automatically equals one customer. Reuse the right authority after a
synthetic two-customer isolation proof. Apply request rate/concurrency bounds at
the same authenticated policy boundary; provider429 handling is not a customer
rate limit. A new paid-plan connector must not create a second spend counter.

Existing router windows are UTC calendar day/week/month. Stripe renewal can fall
on a different date. Do not erase cumulative usage or reset a shared calendar
counter on a webhook. Proposed implementation: a versioned paid-period allowance
contract, with immutable period identity and monotonically reconciled entitlement
receipts. Reuse an upstream period facility if qualified; otherwise propose that
generic contract upstream before claiming renewal support. Until then, no automatic
paid renewal or overage claim. A stale/failed entitlement sync cannot grant more.

Gate: two tenants, parallel requests, depleted cap, revoked key, zero allowance,
unknown price, upstream retry and settlement outage. A denied request causes no
upstream dispatch. Explicitly prove streamed/background/continuation paths, rather
than assuming a passing chat JSON test covers them. Keep a versioned rollback to
the last valid entitlement/policy; rollback never restores a revoked credential.

## 4. Cost records, credits and Stripe meter

The router owns execution usage and cost-reservation/settlement receipts. The
business149 money-touched ledger owns financial rating, credit liability and meter
submission; it must not become another routing authority. Console usage is a
read-only projection of those owners, replacing its demo data only after proof.

Use the router's server-generated event/attempt identity, not a caller correlation
id, as the execution reference. A request retried against two providers can incur
two costs; preserve attempts rather than falsely deduplicate by logical request.
Maintain immutable original provider currency/amount in integer micros, metering
basis, price version, customer identity, timestamps and final/estimated status.
Missing/estimated accounting stays labelled and is not an invented exact invoice.

The proposed business150 ratio is one A$1 credit covering A$0.10 of model cost.
It is a commercial proposal, not a new billing decision made here. Lou must settle
markup, currency conversion, rounding, tax, included allowance, unused credits,
refunds and overage. Record the accepted FX/price version with the rating; do not
re-rate old usage using today's rate or use binary floats for money. A fixed
provider tariff is not the same thing as actual vendor invoice cost.

Use one durable outbox for rated meter events and acknowledgements. Replaying the
same execution event or Stripe webhook must not bill/reset twice. Distinguish
submission accepted from invoice final; reconcile accepted totals against Stripe
and provider statements. The router's short retention window is not the accounting
retention policy: preserve the minimum financial receipt under the approved legal
policy, without retaining prompt content by accident. No live Stripe call here.

Options: direct raw router-to-Stripe forwarding, or a rating/outbox boundary.
Recommend the latter: raw usage is not the approved product price or an invoice.
Budget renewal follows the paid-period contract in Part3, only after an
independently verified payment/entitlement event. Reordered/refunded/duplicated
webhooks need an explicit outcome; delivery retries cannot manufacture credit.

Gate: synthetic replay, out-of-order webhook, failed submission/acknowledgement,
partial usage and two-provider attempt cases. Exactly one financial event per
billable receipt; invoice sum reconciles to rated amounts and the intended policy.
Start with no automatic overage. On rating uncertainty, hold new paid usage or use
an explicitly approved bounded grace policy, never assume free/unlimited access.

## 5. Routing with decision models

Default to deterministic allowed-capability/price/latency rules, measured against
a fixed internal task set. A decision model is an optional classifier, not an
independent source of model entitlement or budget authority. Its output can only
choose inside the authenticated policy's allowlist and admitted price bounds.
Low confidence, unavailable classifier or unsupported output falls back to an
explicit safe deterministic route, not an unpriced premium model.

Current upstream OpenClaw decision-model documentation exposes Choice/Score/
Boolean evaluation and opt-in consumers; selecting it does not replace the chat
model. It documents unpublished ONNX/SubQ/TypeSafe candidates and development/
package prerequisites. The old issue's release/V1 statement is historical, not a
fresh compatibility test. Pin the actual host/plugin interface before adopting.
ONNX/locally hosted Kev are candidates to evaluate first, not installed by this PR.
Hosted Jev, OpenAI Decisions, Liquid or SubQ need supplier/privacy/spend approval
for the evidence they receive; subscription login is not Decisions API access.

NVIDIA Switchyard is an active Apache2 candidate (repository pushed31October2026
in this snapshot). Its earlier installation was observation-only, never qualified
as production routing. Compare quality, overhead, capability/rate failure and
upstream maintenance against simple rules; do not restore removed services just
because they once existed. The Apache2 data-flywheel repository last pushed
16April2026 and is recorded deprecated for new production use: borrow the feedback
pattern only, not its deployment. Any re-adoption retains supplier approval.

Gate: frozen held-out tasks, latency/cost ceilings and task-success evidence for
both classifier and fallback, including prompt injection asking for an expensive
or forbidden route. Report quality/cost trade-offs, not only classifier accuracy.
No paid evaluation is executed here.

## 6. Internal-first feedback and prompt routing

PhaseA uses our agents' authorised internal traces and observed task outcomes.
Phoenix/OpenTelemetry in infrastructure105 was removed; no currently running
stack is assumed. Options are a revived maintained local evaluation stack or a
minimal redacted export/dataset owner. Propose the latter first, and qualify
Phoenix only if its current maintenance and required capabilities justify it.
The old scorer/loop-harness patterns are prior work, not instructions to restore
removed services. No automatic model training or prompt promotion is approved.

Keep financial receipts, operational telemetry and evaluation examples distinct.
Join by opaque event identity; minimise/redact trace content, exclude credentials,
record consent/provenance, enforce retention and access independently. Do not send
raw traces to a hosted judge by default. A judge score is evidence with a rubric
version and disagreement limits, not a ground-truth customer outcome.

Propose a reviewed dataset -> frozen evaluation -> candidate routing/prompt delta
-> human approval -> canary -> measured rollback path. Version routing and prompt
policy independently. Hold out the gate set from tuning and retain failures so
continuous optimisation cannot select only flattering examples.

PhaseB requires explicit customer opt-in, an approved data-use purpose and
contract, redaction/access/delete controls and a demonstrated tenant boundary.
No customer content enters PhaseA or a public issue. Customer opt-in is not a
blanket permission to retain secrets or send content to another supplier.

Gate: a synthetic trace reaches only authorised internal storage, redaction is
proved, deletion/retention works, holdout results are repeatable, and a bad route
or prompt candidate rolls back without changing entitlements or rewriting costs.

## 7. Evaluation and red-team

Extend the existing business153 task set and local bench evidence rather than
invent another score inventory. Preserve completed work and explicitly measure
where new traces/evaluation are still absent. Promptfoo is a candidate for a
local synthetic harness, not an automatically adopted service. Before any run,
verify current maintenance/licence, isolate the runtime, disable telemetry and
remote generation, use only synthetic/test credentials, and prove zero unintended
network egress. Never load real customer prompts to make a demo convincing.

Compare deterministic routing and candidate classifiers on held-out task success,
latency and fully priced multi-call cost. Separate model quality, prompt quality,
router correctness and infrastructure failures. Include tool/proxy and streaming
boundaries only when supported; don't rank unsupported capability as a zero-cost
success. An unavailable evaluator yields no claim, not a passing result.

Ark owns review of tenant isolation, key exposure, prompt-injected routing,
retention/egress and abuse cases. A proposed customer red-team gate belongs as one
line of #117 only if Ark accepts it; this design does not silently add a launch
requirement or claim the gate passed. Lou checks margin evidence; model Elo alone
cannot approve a credit product.

Gate: one synthetic customer request traverses policy admission, priced provider
execution, immutable usage, rated credit event and exactly-once Stripe meter
projection; the depleted cap refuses further dispatch. Adversarial tenant/key/
retry/stream tests cannot cross policy or leak a provider credential. A local fake
Stripe/provider proves protocol behavior only; real approved acceptance remains.

## 8. Haven model-route move

Inventory the remaining LiteLLM-period routes from9 and infrastructure441 by
current owner/consumer/model/capability. Do not confuse a retired source design
with proof every consumer already cut over. Private facadePR5 is not generic paid
traffic, billing support or a reason to expose a subscription to customers.

After OpenBao/customer-as-code prerequisites and exact route approval, qualify
one internal route using a normal policy key and reserve mode. Compare catalog,
authentication, tool/stream/continuation behavior, usage and failure paths against
the existing consumer contract. Reuse stock OpenClaw provider configuration where
supported; do not patch the Gateway to conceal missing router capabilities.
Roll one named consumer at a time with observed usage and rollback evidence.

Keep the former route/key until that consumer's proof passes; revoke it only with
its separate named go. Rollback selects the prior approved route or an explicit
customer-owned key and preserves financial receipts. It must not bypass allowance,
restore a revoked grant or restart retired LiteLLM by assumption. No config edit,
new credential, route switch or Gateway restart is performed by this proposal.

## Acceptance, questions and implementation handoff

The recommendation is an integration direction, not final architecture adoption.
Before approval, Samuel selects product scope and accepts the vendor/maintenance
comparison; Ark reviews key, residency and tenant boundaries; Lou approves the
financial contract. Ask those owners for the unresolved decisions, not a repeat of
facts already decided. In particular, do not ask whether to use OpenRouter.

| Owner | Decisions still needed |
|---|---|
| Samuel | Included product/API scope; supported launch modalities/local-model availability; whether integration direction A fits the product; routing quality/latency acceptance targets. |
| Ark | Australian residency classification for policy/grant/usage/evaluation state, not just a billing copy; approved provider resale/API terms; tenant/retention boundary; whether the proposed one-line117 red-team gate is accepted. |
| Lou | Credit-to-cost ratio, taxes/FX/rounding, included period/renewal/refund rules, unused credits and overage; approved margin threshold and reconciliation ownership. |
| Rig / source owners | Exact router release qualification versus inspected trunk; generic upstream extension acceptance; period/rate/export APIs and compatibility; maintained evaluation runtime. |

Australia is not proved by writing an Australian financial projection while raw
policy/usage/grant state stays elsewhere. Classify every store and the inference
provider path. If an approved contractual residency boundary is unavailable, hold
that product/data class; do not relabel a placement hint as compliance.

The end-to-end gate is the original issue480 gate: one synthetic customer Gateway
request, routed permitted model, cost record, Stripe meter event and tested budget
cut-off. Pin customer-file revision, router/server/provider release, pricing and
rating policy; record denied-dispatch and reconciliation evidence. Test the real
boundary after separately approved prerequisites; fake services are source proof,
not a billable production or live Keycloak/credential acceptance result.

After this design is accepted, use one bounded implementation issue per Part,
cross-link existing owners298/117/172/9/479 and financial149/150 rather than creating
competing trackers. This PR opens no eight-ticket implementation campaign, supplier
change or launch-gate amendment on its own. Deliver the smallest qualified API/
modality before adding feedback automation or more providers. Question the
requirement, remove duplicate owners, optimise the measured path, accelerate the
remaining path, and automate only after its contracts pass.

Rollback is per named customer/route: freeze entitlement growth, hold uncertain
billing, retain immutable receipts, restore the last approved policy/route or the
explicit bring-your-own-key product path. A failed accounting export is not
permission to make unmetered calls; a router outage is not permission to leak a
provider key. Rotations, revocations, paid trials and actual cutovers still require
their existing named approval and Deploy record.

## Sources and verification limits

Read-only source/metadata snapshot31October2026UTC. No router/evaluation software,
model, provider key or billing integration was installed or executed by this
proposal. No price/routing benchmark, production residency attestation or active
consumer migration is claimed. The Platform design is based on pinned upstream
source, not the current state of a private production Worker.

- [Approved eight-part brief](https://github.com/arcforgelabs/platform/issues/480#issuecomment-6510755160) and [NVIDIA prior work](https://github.com/arcforgelabs/platform/issues/480#issuecomment-6510715125).
- [Router purpose](https://github.com/openclaw/clawrouter/blob/6fceb88d4d165ba66281c931b74c3047772a2ef5/PRODUCT.md), [architecture](https://github.com/openclaw/clawrouter/blob/6fceb88d4d165ba66281c931b74c3047772a2ef5/docs/architecture.md), [spend-control contract](https://github.com/openclaw/clawrouter/blob/6fceb88d4d165ba66281c931b74c3047772a2ef5/docs/agent-spend-control.md), [OpenAI manifest](https://github.com/openclaw/clawrouter/blob/6fceb88d4d165ba66281c931b74c3047772a2ef5/providers/openai.provider.yaml), and [self-hosting profile](https://github.com/openclaw/clawrouter/blob/6fceb88d4d165ba66281c931b74c3047772a2ef5/docs/self-hosting.md).
- [Arc Forge private facade proposal](https://github.com/arcforgelabs/clawrouter/pull/5), not included-usage completion.
- [Current OpenClaw decision-model documentation](https://github.com/openclaw/openclaw/blob/main/docs/concepts/decision-models.md), read at this snapshot; pin a compatible implementation revision before any adoption.
- [Switchyard](https://github.com/NVIDIA-NeMo/Switchyard) and [data-flywheel](https://github.com/NVIDIA-AI-Blueprints/data-flywheel). Metadata was checked; no runtime qualification performed.
- [Existing Flow budget client](https://github.com/arcforgelabs/flow/pull/163), [financial ledger149](https://github.com/arcforgelabs/business/issues/149), [credit proposal150](https://github.com/arcforgelabs/business/issues/150), [task set153](https://github.com/arcforgelabs/business/issues/153), [old telemetry105](https://github.com/arcforgelabs/infrastructure/pull/105), and [last LiteLLM routes441](https://github.com/arcforgelabs/infrastructure/issues/441) are prior work referenced by480, not newly revalidated live deployments.

Evaluator maintenance snapshot: Promptfoo is not archived, MIT, pushed31October;
Phoenix is not archived and pushed31October, but GitHub reports NOASSERTION for
its licence. Resolve its actual licence/terms before any adoption; active commits
alone are not supplier approval. Data-flywheel's current README explicitly marks
it deprecated and discourages new production use. These are read-only repository
checks, not installs, network-isolation proof or evaluation results.
