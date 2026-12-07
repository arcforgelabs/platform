# public-guard

The deny list for text that leaves this repo: names of customers, their
people and their old hosts must never reach a public package, page or commit.
Public route step 5 (the plan for showing the design publicly).

| File | What it is | Home |
|---|---|---|
| `denylist.py` | Folds a term to letters and digits, keys it with HMAC-SHA256, and scans text for any run of 1 to 4 words that folds to a listed term. Prints the file and line of a match, never the term. | Public code |
| `deny-hashes.txt` | The list: a `key-check` line, then one digest per line, no name. | Public code |
| `test-denylist.py` | Offline tests with made-up names and a fixed test key. | Public code |
| `customers/deny-terms.txt` | The extra plain terms (former customers, people, old host names). | Private repo only |
| `customers/*.yaml` | `display_name`, `legal_name` and staff mail, read as terms. | Private repo only |
| `PLATFORM_DENY_KEY` | The key, 32 bytes as hex (`public-guard-deny-key` in `docs/secrets/register.toml`). | OpenBao and the GitHub environment `leak-guard` (main only) |

## Rules

- Fail closed. No key, a key that fails the list's `key-check` line, or an
  empty list is an error, never a pass. A wrong key would match nothing, so
  the key check stops it.
  The committed list is empty until the key holder builds it, so the plugin
  release stage refuses until then.
- A hash list without its key tells a reader nothing; with the key, a reader
  can test a guess. So the key never reaches pull request code, also not on a
  same-repo branch: it sits in the main-only `leak-guard` environment, and the
  release job that reads it runs no npm code.
- One home per item: the plain terms stay in the private repo; public code
  holds only the digests.
- Before removing a customer file, retain its leak-check terms in the private
  `customers/deny-terms.txt`. Retirement must not remove privacy protection.
  Keep the folded term set unchanged when no new terms are needed.

## Gateway custody and list contract

The new source helper `platform-public-guard` has only these fixed forms,
with one full lowercase 40-character reviewed **main** commit (no aliases,
paths, extra flags or caller input):

- `prepare SHA`: use the existing gateway certificate session to read
  `secret/data/platform/public-guard/deny-key`. Only if absent, generate
  32 random bytes as hex and create with KV-v2 CAS=0. Keep version 1; refuse
  malformed, replaced, deleted or destroyed custody. No rotation, overwrite
  or restore operation exists. Build using the existing reviewed
  `denylist.py` owner and private merged `customers/deny-terms.txt` plus
  `customers/*.yaml`, entirely in the gateway process. The key never enters
  argv, environment, disk artifacts or receipts.
- `list SHA`: return only the digest artifact of that preparation on stdout.
  The fixed root-only artifact is `/var/lib/platform-public-guard/SHA.txt`;
  there is no arbitrary file reader and this operation never reads the key.
- `verify SHA`: read existing custody (never initialize), rebuild in memory
  and require the committed `scripts/public-guard/deny-hashes.txt` to match
  **all** digests and its key-check exactly. Output metadata only. A wrong
  key, incomplete list, changed terms or missing list is a refusal.
- `secret SHA`: verify custody and every merged digest. Recheck the live
  environment. Seal the existing key with system libsodium in memory. PUT only
  the environment secret. Reserve a durable receipt before the request.
  Do not initialize custody, overwrite a secret, retry a PUT or rotate a key.
  Return metadata and a placement ID. This is not stored-key proof.
- `activate SHA`: repeat the custody, list and environment checks. Require
  a successful main-only key-proof job for that placement and exact source.
  Recheck secret metadata. Reserve another durable receipt. Set only the
  repository variable `LEAK_GUARD=on`. Read it back. Never retry a write.


`prepare` and `verify` output only source/repository/shelf, digest artifact
SHA-256, byte count and result. Output is withheld until the certificate
owner successfully revokes its token. Preparation atomically publishes an
immutable digest-only artifact; a different existing artifact is a refusal.
A custody write can survive a later failure: reconcile that custody without
rotating it. CAS races and failed requests are not automatically retried.

The helper uses the existing main-only source resolver/unpacker, private
root scratch and immutable shelf. It holds `public-guard` exclusively, then
`gateway-role` shared. It requires the configured code/data repository to
be the same private `arcforgelabs/platform` with default branch `main`; a
future split needs its existing data-source owner, not a guessed fallback.
It refuses a source whose helper differs from the installed bytes.

The source defines five exact Arc-only wires:

- `1646 public-guard-prepare SHA`: hardware approval.
- `1646 public-guard-verify SHA`: hardware approval.
- `1646 public-guard-list SHA`: no-stop, digest-only output.
- `1646 public-guard-secret SHA`: separate hardware approval.
- `1646 public-guard-activate SHA`: separate hardware approval.

Selector, client, sudo and lane rules permit only these fixed modes.
The shelf list includes the helper. New sudo rules need a full role run.
Independent review and normal job admission remain necessary.
This source neither installs nor admits a live job.
Each write needs fresh job admission. Earlier hardware approval does not carry
forward. These wires grant no other target, repository, secret or variable.

After preparation, retrieve `list SHA` through the fixed admitted result
route, compare its SHA-256 and byte count with the preparation receipt, and
commit only that output as `deny-hashes.txt` in a reviewed PR.
After merge, use `verify NEW_SHA` to bind the committed list to custody and
merged terms. A new customer file or term requires a rebuild and another PR.
The source PR owner handles this publication separately.

### Placement and activation contract

Samuel authorized the existing App's **Environments: write** and
**Variables: write** grants. The REST permission key is `actions_variables`,
not `variables`. This source requests no wider grant. Source reads retain
one contents-read token. The release owner uses another repository-limited
App token. It asks for `actions:read`, `environments:write` and
`actions_variables:read` for placement. Activation asks for
`actions:read`, `environments:read` and `actions_variables:write`.

The installed environment reader must equal the selected source bytes.
It must report `main-only-protected`, with one exact branch policy for
`main`, no tags and no admin bypass. The immutable environment ID must
stay the same. No environment or protection setting is written here.
The gateway role installs `libsodium23` for sealed-box encryption.
The key stays in gateway process memory during placement. It never enters
an argument, environment, disk file, exception label, receipt or log.
The repository ID comes only from the verified private Platform API object,
not caller input. GitHub environment-secret endpoints use that numeric ID.
The only secret PUT path is:

`PUT /repositories/{fixed-platform-id}/environments/leak-guard/secrets/PLATFORM_DENY_KEY`

The helper uses complete bounded inventories. A 403, 404, timeout, malformed
reply or incomplete page is not absence. An existing secret without this
owner's intent is a refusal. The switch must be absent or exactly `off`.
Any other prior value is a refusal. There is no repository-secret fallback.

#### Durable no-replay receipts

The fixed root-only directory `/var/lib/platform-public-guard` holds:

- `placement-intent.json`: source, environment ID, custody version,
  list hash, public key-check and a fresh non-secret nonce. Fsync the file
  and directory before PUT. The helper never removes this reservation.
- `placement-observed.json`: the placement ID and exact secret metadata.
  A successful HTTP reply and a matching GET still do not prove the key.
- `activation-intent.json`: placement ID, metadata, proof run, source and
  prior switch. Fsync before POST or PATCH.
- `activation-verified.json`: intent and the switch readback.

The files are immutable. Changed bindings stop the job. A second `secret`
call only observes an existing placement intent. It never sends another PUT.
If the first reply was lost but the secret is present, it can record metadata.
That result remains key-unverified. If the secret is absent, stop for operator
reconciliation. Do not clear the intent, rotate custody or recreate the key.
A stopped activation can succeed on readback only when its reserved switch
is already `on` and all proof still holds. Otherwise stop. Never send
another POST or PATCH. Preserve the original job and its receipts.

GitHub has no conditional create for this secret or compare-and-set for the
variable. The owner rechecks before writing. An independent concurrent admin
write can still race those checks. Keep other writers out during this cut.
The helper never treats metadata as cryptographic proof.

#### Stored-key proof before activation

GitHub does not return secret plaintext or a secret-value digest. Therefore
secret metadata alone cannot prove that its stored value matches custody.
Activation requires a separate supported GitHub Actions proof, before the
repository switch is turned on. The existing leak-guard job cannot supply
this proof: its condition already requires that switch.

Reuse the existing `plugin-clawhub-release.yml` workflow. Run **Fergus**
with **dry_run=true** from main. This is validation, not publication.
The helper never dispatches a workflow or runs a publisher. An authorized
workflow operator starts the existing validation run after placement.
No new workflow, Actions-write grant or public release is added here.

The trusted `pack` job gives the actual environment key only to its
`Stage the self-contained payload (leak and symlink checks)` step.
That step calls `Matcher.ready()` through the existing Fergus stage owner.
It rejects a missing or wrong key, an empty list and unsafe payload content.
Before assembly, the trusted entrypoint uses that matcher to check a clean
fixture and reject a fixture containing one matching private term.
Only a keyed content denial counts; an unrelated scan failure stops the run.
The private fixture stays outside the staged tree and is removed on exit.
The result names no private term, file content or key.
The earlier test job runs npm without the key. The pack step itself runs no
npm or PR code with the key. The existing workflow supplies the secret to
that isolated step through GitHub's normal step environment. The gateway
placement process never puts the key in its own environment.

Start one validation run after the secret's update second. Do not use a
rerun. Keep the returned placement ID with the original job. Use the proof
run's full main source for `activate SHA`. A moving main can select a new
source; that source must still pass helper, list, custody and proof checks.
The release owner has Actions read only, so it cannot start or rerun jobs.

Activation requires all of the following:

- Exact reviewed workflow, Fergus stage owner and denylist owner bytes.
  Their SHA-256 contracts are pinned in the helper. A changed contract needs
  fresh review, not a silent fallback.
- Exactly one fresh successful run at the selected full main source, from
  this repository. Its title must be
  `plugin-clawhub-release.yml [fergus] validation`. The pinned workflow
  derives that title from the Fergus and dry-run inputs.
- Event `workflow_dispatch`, branch `main`, first attempt, completed
  success and a start time strictly after the stored secret update time.
- One successful `pack` job with the completed successful stage step.
  A skipped job or step is not proof. The bounded job list must be complete.
- Unchanged secret metadata and exact environment protection after proof
  and after the switch write.
- The current merged list rebuilt from the current custody and private terms.

The proof binds to the placement through the exact source, immutable
placement receipt, fresh secret update time and unchanged secret metadata.
Its run ID is fixed in the activation receipt before the switch write.
A validation run from before placement is never proof for this placement.

The secret's key-check must match that verified list. The proof does not export
the key. A changed secret, list, environment or custody stops activation.
Fergus publication and plugin installation remain separate work.

### Acceptance still pending

Offline fixtures prove the local contract only. They do not prove actual App
permission acceptance, GitHub response shapes, environment-secret resolution,
workflow identity, branch denial, hardware admission or installed bytes.
Review and merge the source. Install it through the admitted role route.
Run new hardware-admitted placement and activation jobs, with the existing
Fergus dry-run proof between them, and record the actual results. Do not repeat the completed
custody preparation or rotate its key. No earlier approval carries forward.

## Check

```sh
PLATFORM_DENY_KEY=... scripts/public-guard/denylist.py check <path>...
```

Exit 0: no match. Exit 1: a match (file and line printed). Exit 2: not
ready (no key or no list).

Offline proof (synthetic terms and keys only; no provider acceptance claim):

```sh
python3 scripts/public-guard/test-denylist.py
python3 ansible/roles/gateway-runner/tests/test-platform-public-guard.py
python3 ansible/roles/gateway-runner/tests/test-internal-backup-custody.py
```
