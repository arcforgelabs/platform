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

## Build the list (key holder)

```sh
PLATFORM_DENY_KEY=<hex from OpenBao> scripts/public-guard/denylist.py build \
  --terms customers/deny-terms.txt --customers customers
```

Commit the new `deny-hashes.txt` in a pull request. A new customer file or a
new term means a rebuild.

## Check

```sh
PLATFORM_DENY_KEY=... scripts/public-guard/denylist.py check <path>...
```

Exit 0: no match. Exit 1: a match (file and line printed). Exit 2: not
ready (no key or no list).

Tests: `python3 scripts/public-guard/test-denylist.py`.
