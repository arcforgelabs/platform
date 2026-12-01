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
- `secret SHA` and `activate SHA`: **blocked, no writes and no key reads**
  under the approved existing App permission contract; see below. They are
  explicit refusals, not implemented placement or activation.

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

The source defines three exact Arc-only wires:

- `1646 public-guard-prepare SHA`: hardware approval.
- `1646 public-guard-verify SHA`: hardware approval.
- `1646 public-guard-list SHA`: no-stop, digest-only output.

Selector, client, sudo and lane rules permit only these fixed modes.
The shelf list includes the helper. New sudo rules need a full role run.
Independent review and normal job admission remain necessary.
This source neither installs nor admits a live job.
No wire permits `secret` or `activate`.

After preparation, retrieve `list SHA` through the fixed admitted result
route, compare its SHA-256 and byte count with the preparation receipt, and
commit only that output as `deny-hashes.txt` in a reviewed PR.
After merge, use `verify NEW_SHA` to bind the committed list to custody and
merged terms. A new customer file or term requires a rebuild and another PR.
The source PR owner handles this publication separately.

### Exact no-new-grants limitation

The existing installation metadata observed on 2 December 2026 grants
`actions:read`, `administration:write`, `checks:read`, `contents:write`,
`issues:write`, `metadata:read`, `pull_requests:write`, `secrets:write`; it
has neither `environments` nor `variables`. GitHub
[documents the endpoint permissions](https://docs.github.com/en/rest/authentication/permissions-required-for-github-apps):

- `PUT /repos/{owner}/{repo}/environments/{environment_name}/secrets/{secret_name}`
  requires **Environments: write**, not repository Secrets: write. Even its
  public-key and secret-metadata reads require Environments: read.
- `POST /repos/{owner}/{repo}/actions/variables` and
  `PATCH /repos/{owner}/{repo}/actions/variables/{name}` require
  **Variables: write**. The workflow reads the repository `LEAK_GUARD` variable;
  an environment variable is not a substitute for its job-level condition.

No new grants are authorized. The helper therefore requests neither
permission and performs neither write. Repository-secret fallback, PAT
input, raw-key output and speculative success are forbidden. Main-only
environment protection alone does not solve this separate permission gap.

Any later authorized placement owner must first reverify the protected
main-only environment and the committed list against custody, refuse an
unexpected existing secret or uncertain prior effect until reconciled,
place only environment `PLATFORM_DENY_KEY`, and retain a verifiable binding
before setting only `LEAK_GUARD=on`. This helper supplies no such placement
or activation receipt; readiness stays blocked, not silently downgraded.
Fergus publication and plugin installation are not part of these commands.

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
