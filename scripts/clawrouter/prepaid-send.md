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
