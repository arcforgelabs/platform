# Draft Deploy: ClawRouter activation for every account (first box: the team server)

Not an active Deploy record or approval. Copy it into its own issue with
.github/ISSUE_TEMPLATE/deploy_record.yml; fill Source with reviewed merged main.
Replace every uppercase placeholder with observed values before preflight/go.

### Target
prod-forge-gateway (role switches, two placed keys); the live router
clawrouter.arcforge.au (per account: one OpenAI grant; per box: one policy
and one key, all made by `ensure-box`); the first team server box (its role
run). No new supplier.

### Change
Turn on the shared router for every account (Samuel, 11 and 14 Nov 2026: one
router that Arc Forge runs; each account, our own team console included, is one
tenant on the router and one customer in Metronome; each box spends inside the
budget of its plan). Transcription is one use, not the goal. The order runner's stage 8 then makes the box's policy, budget
(catalogue `router_budget_aud_month`, reserve mode) and key, and the box's role
run binds the stock `clawrouter` plugin to that key (models.providers.clawrouter,
SecretRef `/clawrouter/apiKey`). Chat keeps the box's own default model; the
router's granted models are there to pick. Audio transcription uses the stock
adapter: `gpt-4o-transcribe` on `/v1/native/openai/v1/audio/transcriptions`.

Facts that set this shape (14 Nov 2026):
- `/v1/audio/transcriptions` gives 404 on our router. That is expected: the
  stock adapter uses the native OpenAI route, never the generic one.
- The native route gives 401 without a key. A box key fixes that.
- The adapter takes only `gpt-4o-transcribe`. `whisper-1` (Haven's Summarize
  skill) is not on this path and needs no router change.
- Transcription needs an OpenAI **API** grant (metered). A ChatGPT
  subscription grant cannot do it. The router already holds one OpenAI API
  grant (register row `clawrouter-clawsweeper-keys`, US$20 a month, for
  ClawSweeper only).
- The stock adapter is in OpenClaw 2026.11.5-beta.1 and later. Stable
  2026.11.3 and the pinned 2026.10.9 do not have it. `openclaw_gateway_clawrouter_audio`
  stays false until the box runs a release with the adapter.
- Reserve budgets can answer `pricing_required` for a file upload with no
  price ceiling. The proof step tests this; a fix is a router price row, never
  soft mode.

### Gates before this record opens
1. DONE 14 Nov 2026 13:32 UTC: Samuel approved metered OpenAI API spend for boxes, own project, US$20 a month cap (decision card in
   the thread "Get ClawRouter working for the team server").
2. Deploy #1196 applied (Access lock on /v1/admin; the job reads its token).
3. DONE: read-only router report (Arc, #1260, 14 Nov 2026). Live router is
   clawrouter-edge 0.4.0 (October 2026): one `default` tenant, no
   budget-limits API, no budgetMode, no price-row API, no transcription offer.
   No settings changed.
4. DONE in the pull request "ClawRouter: box template in the catalogue, one
   OpenAI grant per account": the router-side steps 2 and 3 below are gateway
   job code (no console hand step), written against the v0.5.0 API.
5. DONE 15 Nov 2026 03:57 UTC (Deploy #1287 closed): router upgrade to the latest upstream release, its own Deploy record.
   Route (Samuel left the choice to us, 14 Nov 2026 14:24 UTC; Arc's audit
   #1276): in-place upgrade of `clawrouter-edge` to release v0.5.0
   (`608050e`). A clean start on the same Workers has no upstream recipe:
   the Durable Object state stays. Live edge is already at migration tag
   v5, as v0.5.0 is, so no class migration. A new OpenTofu stack
   `tofu/clawrouter-router` adopts the Worker with import blocks and uploads
   Arc's pinned bundle (#1279). Before the apply: `platform-clawrouter
   snapshot`, the live source identified (#1279 part B), the usage queue
   empty. Rollback is a forward fix only (upstream: the grant boundary is
   forward-only). `clawrouter-private` is not changed. Wrapper fixes for
   the v0.5.0 API are in PR #1261.
   Access stays with Deploy #1196.
6. DONE in PR #1261: each product that sells a box has a plan budget in
   catalogue/boxes.json (`router_budget_aud_month`): `team-server` A$200,
   `personal` A$20 (Samuel's card, 14 Nov 2026 13:45 UTC; drafts until the price lock).
7. Metronome customer per account at a plan order, not only at the first
   credit top-up: PR #1272 (`meterAccount` on the first paid or A$0 plan
   invoice; ingest alias = account ID, as the meter sends). The meter's key
   (`clawrouter/metronome-key`) and the console's credits key must name the
   same Metronome environment (sandbox or live), or events have no customer.

### How it will be applied
NOT RUN. Each step needs the one before it.
1. Arc, OpenAI Platform, with `/desktop` on Samuel's virtual desktop (he signs in and
   touches his YubiKey there): a new project "arcforge boxes" with a monthly project
   budget of US$20 (Samuel's card, 14 Nov 2026 13:32 UTC); one API key in it. In
   the same sitting Arc sends it from the clipboard with
   `1166 order-place-key-openai-boxes` (slot `openai-boxes`, file
   `clawrouter/openai-boxes-key`; no YubiKey). Then set register row
   `clawrouter-openai-boxes-key` live with its made date.
2. No separate job (changed 15 Nov 2026). The router keeps an upstream grant
   per policy or per tenant only (upstream `resolveGrantPool`, v0.5.0), so one
   grant cannot serve every account. `ensure-box` sets the account's grant
   `tenants/<account id>/openai` (an api_key grant with that key) before the
   box policy, and keeps a usable one. The providers and models come from the
   reviewed `box_template` in catalogue/router.json (`openai/gpt-4o-transcribe`
   and, from 17 Nov 2026, the plan's routing default `openai/gpt-6-luna`), not
   from a policy in the router console. The box's role run sets
   `agents.defaults.model.primary` to `clawrouter/openai/gpt-6-luna` when the
   box has no default model of its own (Samuel 17 Nov 2026: OpenAI for V0,
   Luna until V1, DeepSeek in V1).
   A box policy with no grant of its own could fall back to a Worker
   environment key; the grant first stops that.
3. DONE in Deploy #1287 part E (before the router upgrade): Arc's
   `1287 clawrouter-rotate-admin-token` makes the admin token on the gateway
   and sets only its hash on the Worker (row `clawrouter-gateway-admin`).
   YUBIKEY: one approval for its 1 hour key's mint and revoke.
4. Pull request: `platform_clawrouter_enabled: true` for group gateway in
   ansible/inventory/hosts.yml (the meter stays off: Metronome is sandbox).
   The role writes the marker only when `admin-token` and `openai-boxes-key`
   are both root-only files; else it prints why the router step stays off
   and the run goes on. Merge after step 1, then `role-run SHA`. Check: the
   run shows "Write the ClawRouter enabled marker" changed, and no
   "router step stays off" line.
5. The order reaches stage 8: `platform-clawrouter ensure-box` comments
   "OpenAI grant set; policy box_BOX set (...); key made" on the order's record.
6. When the team server runs a release with the adapter: pull request that
   sets `openclaw_gateway_clawrouter_audio: true` for that box, then its role
   run.

### Proof
- On the box: `openclaw models list --all --provider clawrouter` lists the
  template's models; no key shows in the output.
- On the box: `openclaw models status` shows the default model
  `clawrouter/openai/gpt-6-luna`, and one short chat turn answers.
- On the box (no OpenAI key of its own): `openclaw memory status --deep` shows
  memory search on `openai/text-embedding-3-large` through the router, with no
  error.
- A short test clip through the box's normal media path gives a transcript;
  the router usage for `box_BOX` shows one `gpt-4o-transcribe` request.
- A call with no key on `/v1/native/openai/v1/audio/transcriptions`: 401.
- The box key on `/v1/admin/policies`: refused.

### Result
NOT RUN.
