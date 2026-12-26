# Dedicated prepaid send for #2380

Inactive private module. No public route, deployment, credential or signing
authority is included. Run `node --test scripts/clawrouter/prepaid-send.test.mjs`
with Node 24 or later for SQLite and WebCrypto proof with a synthetic transport.

## Trust boundary

Use a single persistent tenant SQLite Durable Object across policies, retries
and key rotations. Install `installFence(storage)` at initialization. Construct
`dedicatedSender` inside that object with the account derived from authenticated
tenant routing, the deployment-pinned production wallet Ed25519 public CryptoKey
and a synchronous private `current(policy, resource)` lookup. It must read the
same object's verified installed identity, policy, revision, mode, price,
model, active/frozen state and dedicated credential in the fence transaction.
All identity fields in the signed array through freezeId must match the row.
Never reconstruct this record from caller input or labels. Activation must
verify exclusive key ownership and restricted permissions independently.
Bind exactly one fixed native fetch transport with no retry wrapper. Testing
overrides, credentials and the state reader cannot come from a request.

## Wallet signer

Before signing a pilot, set ARC_PREPAID_INSPECT_ACCOUNT to the single
verified account on a control-only release. The authenticated private
POST /v1/admin/prepaid/policy accepts the usual account and nonce with an
empty payload object. Keep its policyId and generation in private custody.
The policy authority must already be initialized, with exactly one enabled
service box for the account and explicit OpenAI access. Remove the inspection
setting after pinning the pilot. Every pilot allowance install rechecks
the live policy and generation, even with inspection disabled. Closing
an old allowance remains possible after policy drift. A policy match alone
does not establish key ownership, funding or authority to dispatch.

The private service receives a server-created ticket containing the existing
Wallet.claim_ai result as `claim`, plus `priceId`, `maximumE8`, `sha256`,
`input` (text), `outputLimit` (positive integer) and `signature` (64 raw
bytes as Uint8Array). The optional second argument is the server abort signal.
For this pilot only the fixed text Responses body below is supported. Route
unsupported prepaid operations to a refusal before reservation and never
fall back to a shared key. This source does not change existing image routes.

Before reserving, serialize the exact operation with `operationBytes`. Hash
those bytes with SHA-256. Use scripts/billing/prepaid_ticket.py to persist the lowercase hex digest alongside the
original verified quote under the wallet lock. Only the winner of reserve_openai can seal a new hold. A crash before sealing leaves it unavailable for signing. Never backfill or release on timeout. On successful committed
claim only, sign `admissionBytes` with Ed25519 using those persisted fields.
Do not sign arbitrary data, a caller-supplied digest, a new quote or a replay.
The signer is responsible for checking the quote covers model, input,
output limit, price revision, FX and full maximum AUD debit. A later request
must reuse both IDs. Do not return the signature to the end user.

The signing message is the UTF-8 encoding of this ordered JSON array,
without whitespace, newline, BOM or extra hashing. All fields are ASCII
strings except version, revision, at, expires, ceilingMicros and maximumE8,
which are positive safe integers. Times are UTC milliseconds. In Python
use `json.dumps(values, separators=(",", ":"), allow_nan=False).encode("utf-8")`.

```text
["arcforge-prepaid-v1","production","POST","https://api.openai.com/v1/responses",account,customer,contract,grantId,purchase,project,serviceAccountId,keyRef,version,revision,policy,resource,freezeId,supplier,requestId,reservationId,model,at,expires,ceilingMicros,priceId,maximumE8,sha256]
```

Synthetic signer fixture, expired by design. Exact body bytes and signing
bytes follow, one per line without the line separator.

```text
{"model":"model.1","input":"hello","max_output_tokens":32,"store":false}
["arcforge-prepaid-v1","production","POST","https://api.openai.com/v1/responses","c00001","customer","contract","grant","purchase","proj_fixture","svc","key",1,2,"policy","box","aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","openai","r1","hold1","model.1",1000,2000,247,"daily",37050,"abfc6d90c09596c68eecccda593ac6551799a8930e546980183ed3f216e625e2"]
```

The signing bytes have SHA-256
`5792acabb22c96a2b45fffc8c9461046eb363e85333f546d5b5c6dee328bdce5`.
For non-ASCII text hash the exact outbound bytes produced by the Worker
serializer. Do not normalize or reformat the request after admission.

## Remaining integration

At upstream `2572a527`, branch after authenticated selection in
`worker/proxy.ts` `proxySelectedOwned` (bundle line 44328), before the
legacy soft budget decision at 44388. Keep existing authorization and policy
checks. Dedicated paid requests must return through the tenant object instead
of the ordinary egress at 44582–83 or alternate at 44649. Exclude any
unprotected background, direct or alternate operation for dedicated identities.
The legacy `worker/ledgers.ts` dispatch marker at 9047 alone cannot prove
single use. Keep legacy settlement and daily sender off this new path.

Treat all errors as pending. Never infer non-use from transport failure.
The private caller must parse and authenticate successful usage and record
the provider request and response IDs before acknowledging reconciliation.
Do not forward raw provider headers or use a 200 as cost evidence. No private signing authority,
credential reader, receipt publisher or upstream patch is active here.

## Optional Worker overlay

This patch is for openclaw/clawrouter at 2572a527. Normal and staging builds
exclude prepaid-overlay.patch and its private modules. Only a reviewed
`prepaid_overlay=v1` entry in bundle/RELEASE opts the hosted build in. This
requires a separate SQLite Durable Object migration for PrepaidDispatch and
verified bindings before cutover. Do not deploy this cut alone. Without
authoritative classification the guard denies
Arc Forge box traffic, including legacy boxes. Preserve the running release
until the inventory, bindings and client request IDs are ready.

- The wallet client classifies {account,policy,generation,credentialId} against
  a current tenant assignment for each authorization. Only exact "legacy"
  allows normal provider selection. Require positive verified legacy membership
  and freeze and drain older HTTP, socket and background work before transitions.
  Dedicated, pending and unknown owners cannot use alternate grant paths.
- Only a dedicated service proxy key matching box_<resource>_key can submit a
  POST /v1/responses with a stable Idempotency-Key, an explicit catalogue
  model, text input and max_output_tokens. No streams, tools or continuations.
  Reuse the same ID on retries. The authenticated private wallet must scope
  the ID to its owner, enforce durable uniqueness and verify the policy
  generation, provider controls, service tier, model, price, current binding,
  input digest, hard limits, funds and output cap under the reservation lock.
  These checks are required because this path exits before prepareSelected.
- Wallet admission receives the classification fields plus resource,
  requestId, catalog, model (upstream), input and outputLimit. Return
  {status:"claimed",ticket} once with signature as Uint8Array, or return
  status "insufficient" (402), "duplicate" (409) or unavailable (503).
  Never retry after an uncertain result. Preserve the hold until reconciled.
- ARC_PREPAID_DISPATCH.getByName(account).dispatch(ticket) is a private
  tenant object RPC wrapping dedicatedSender above. It records the provider
  usage observation before returning a successful Response.
  External callers must have no direct path to the object or wallet.
- ARC_PREPAID_VERIFY_KEY is the pinned wallet public verification key as
  64 lowercase hex characters. ARC_PREPAID_CUSTODY.readDedicated receives
  account, project, serviceAccountId, keyRef, version and revision. Require a
  private authenticated service restricted to that exact installed binding.
  It returns the same fields plus responsesOnly and the dedicated credential.
  The credential is transient. Never persist it in the identity table.
- The trusted installer must maintain prepaid_identity for policy and resource.
  Its binding JSON contains the current metadata described above plus
  identityVerified, responsesOnly and expires (UTC milliseconds). Freeze and
  update this table on the same object before retiring credentials.

## Private wallet binding

ARC_PREPAID_WALLET must be a private Fetcher service binding restricted to
this Worker and its tenant objects. The bridge must verify the caller and
use authenticated transport to the pinned production gateway. Never register
a public bridge endpoint. The synthetic origin https://wallet.internal is
only a routing label inside the binding. There is no global fetch fallback.

The separate prepaid-relay-worker.mjs entry is disabled until a reviewed
direct HTTPS origin replaces the empty pin. Restrict the named WalletRelay
entrypoint to this service binding and do not configure a public route. Keep
ARC_WALLET_MTLS on the relay alone. The gateway must require client TLS and
verify the exact certificate fingerprint. Verify reachability independently.
[Cloudflare mTLS bindings](https://developers.cloudflare.com/workers/runtime-apis/bindings/mtls/)
cannot present client certificates to Cloudflare-proxied origins. No
certificate, gateway listener, DNS change or binding is installed here.

Each operation sends one POST of UTF-8 JSON {nonce,at,payload} with a fresh
128-bit lowercase hex challenge and UTC millisecond time. The gateway rejects
replays, authenticates its peer and echoes the challenge in the response.
Responses must be compact ASCII JSON with exact keys, no duplicate fields,
HTTP 200 and application/json. Limits are 1 MiB request, 16 KiB response and
five seconds. Never log bodies, tickets or raw bridge errors.

- /v1/classify returns {nonce,mode}. Only explicit legacy continues to
  ordinary routing. Only dedicated permits a subsequent admission attempt.
- /v1/admit returns {nonce,status} for duplicate or insufficient funds.
  A claimed reply adds ticket {claim,priceId,maximumE8,sha256,signature}.
  The client decodes the 128 lowercase hex signature characters and supplies
  the original input and outputLimit. No prompt is returned by the gateway.
- /v1/observe accepts the durable observed receipt and returns
  {nonce,status:"recorded"}. A lost reply leaves the existing receipt
  available for reconciliation. Only the same verified observation can be
  replayed with a fresh envelope. Never repeat the provider request.

The private usage(account, requestId, reservationId) reader returns held or
observed. Observed includes the request hash, supplier request ID and the
event fields expected by Runtime.record_usage. It never returns credentials,
input or output text. Missing observations do not prove non-use. An authenticated
reader must verify the source, attest the observation for verify_usage and
match it to the stored claim before daily supplier cost reconciliation. No
debit follows from token counts alone. The installer, bindings, wallet signer
and authenticated bridge transport still need installation and verification.

## Local allowances

The overlay is still excluded by default. For a separate reviewed cut,
ARC_PREPAID_MODE=allowance disables ticket and, by default, legacy routing for Arc boxes.
Use this only once every affected box is mapped or intentionally paused.
ARC_PREPAID_CONTROL=enabled admits the private gateway operations.
ARC_PREPAID_SEND=enabled separately permits local dispatch. Turn off sending
first for rollback, close all pools and import all slots before switching
modes. Retain the same tenant object and SQLite history across upgrades.

For a single-policy rollout, pin ARC_PREPAID_PILOT in the reviewed Worker
deployment to compact JSON. The first row must be the sole dedicated policy.
List each verified legacy policy individually after it. Example with fake IDs:

```json
[["c00001","box_b00001","one","dedicated"],["c00002","box_b00002","two","legacy"]]
```

The columns are tenant, policy ID, policy generation and route. Never generate
legacy rows by subtracting the pilot from the customer list. Reconcile them
against the gateway ownership inventory and authenticated live policy versions.
Only the dedicated account can receive prepaid control commands. Missing rows,
changed generations and mixed owners stop admission. This setting cannot be
used in ticket mode. Freeze and drain before changing inventory, including
rollback, and keep the enrolled account out of shared credential refresh.
Removing the variable restores all-dedicated allowance routing. Do not remove
it as a way to re-enable a legacy policy.

Install uses the signed edge_allowance.message format, one active allocation
per tenant. The trusted issuer locks the full amount before signing. The
per-call maximum must include the model's full input byte limit, request
overhead and maximum output tokens. The object enforces these signed limits
and caps validity at 60 seconds within one UTC day. At most 1,000 slots
and 100,000 total USD micros are admitted. Reinstalling the same signed
allocation restores the transient credential after a cold start. A missing
credential blocks calls. Reinstall cannot restore capacity or reopen a
closed allocation. No private key, input text or response text is journaled.

Each local call consumes one slot and both dispatch IDs in one SQLite
transaction before egress. There is no admission, custody or publication
request to the gateway on the local call path. An ambiguous result retains
the slot. The gateway must pull the receipt later. Never infer a release
from expiry, network loss, an empty retry or a missing receipt.

### Gateway controls

POST compact JSON {account,nonce,payload} to the exact Router host and
/v1/admin/prepaid/install, /close or /slot under that prefix. The response
is {account,nonce,result}. Use a fresh 32-character lowercase hex nonce.
Verify the gateway's actual destination, echoed account, nonce, allowance
and exact result before accepting a reply. No redirect or automatic retry.
All controls require the Router admin bearer token and a verified
[Cloudflare service-token assertion](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/authorization-cookie/application-token/).
Pin ARC_PREPAID_ACCESS_AUD and ARC_PREPAID_ACCESS_CLIENT_ID to the intended
application and service token. Browser sessions are ineligible.

- Install takes {allowance,signature} and returns {allowanceId,closed:false,consumed}.
  The existing installed identity must also match generation and credentialId.
- Close takes {allowanceId} and returns {allowanceId,closed:true,consumed}.
  This operation permanently closes even a never-installed ID. The gateway
  must verify the target matches the original funding account.
- Slot takes {allowanceId,slot}, numbered from 1 through consumed. It returns
  {allowanceId,slot,requestId,reservationId,at,sha256,receipt}. Import every
  consumed slot before releasing unused funds. A held receipt keeps its
  own maximum reserved for later reconciliation.

Both dedicated routes derive requestId once at authenticated ingress as
req_ plus lowercase SHA-256 hex of UTF-8 JSON.stringify([account, key]),
where key is the validated Idempotency-Key. Retries across modes or boxes
within an account share the same ID. Different accounts can reuse the same
client key without colliding in the gateway. Keep this namespace stable.

## Dedicated route ownership

The optional prepaid overlay adds a separate identity switch. The installed
Worker has no new bindings from this source change. Before rollout, bind
ARC_IDENTITY_VERIFY_KEY to the dedicated gateway identity public key, distinct
from ARC_PREPAID_VERIFY_KEY. ARC_IDENTITY_RECEIPTS.signReceipt(account, bytes)
requires a private Router-only signer with its public key pinned independently
on the gateway. Neither signer may issue supplier credentials.

Both ARC_PREPAID_CONTROL and ARC_PREPAID_IDENTITY must be enabled for
POST /v1/admin/prepaid/identity. Keep public inference off during setup.
Commands and receipts use different signed byte formats in identity_client.py
and prepaid-identity.mjs. Only credential metadata and evidence digests cross
this interface. Verify protected custody separately on every key change.

1. Prove all legacy writers frozen and all previous dispatches accounted for.
   The first freeze requires an independent proof digest and previous revision.
2. Close outstanding allowances. Check a fresh signed read for drain and epoch.
3. Replace the exact previous revision with the next verified version while
   frozen. Verify credential restrictions, immutable ownership and custody
   outside this protocol before signing. Read back on uncertainty.
4. A separate approval covers the exact routes and expiry. After resume,
   Runtime.confirm_resume must independently read back the active revision
   before issuing funds. A lost reply requires reconciliation. Never blindly
   retry a replace, resume or first freeze.
5. To suspend, stop renewal and sending, freeze, close pools and preserve
   pending usage and identity history. Never re-enable shared fallback.

The adapters require an installed authority to verify signers, proof digests,
effective permissions, approval, clock, lease and current owner. A successful
local test cannot supply that authority or demonstrate exclusive live custody.
