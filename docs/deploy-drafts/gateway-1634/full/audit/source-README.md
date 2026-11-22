# Prepare the offline reader’s `/src`

Run `python3 -B full/audit/source.py prepare "$reader_source"` from the draft directory, as the host runner UID. Supply an **existing, empty directory under a private, single-writer parent**. Do not mount the result unless the command succeeds. On failure discard the task-owned partial directory. Preparation needs the reviewed files, Python and Git; it does not read the checkout’s `.git` or require a remote. Only the listed Python entry point and its dependencies are copied. Neither candidate inputs nor the online intake script supply reader code.

Bind the result **read-only** at `/src`; keep the host ownership. Its directories are 0755, files 0644 (including under umask 077). A different non-root consumer UID needs a protected Git config **inside the isolated reader**, e.g. a read-only `/etc/gitconfig` containing only:

```ini
[safe]
    directory = /src
```

Do not trust `*` or change the host's global config. The historical verifier sets its own subprocess environment, so ambient `GIT_CONFIG_*` settings are not reliable here.

## Review the witness

`source-witness.json` is canonical sorted JSON keyed by original Git object ID. Join each `lines` array with LF; this preserves trailing newlines. Blob and commit records contain the original payload, tree records are `git ls-tree` text. These tree records necessarily reveal sibling names, modes and object IDs, but not sibling contents. The 21 unique objects are three original commits, thirteen path-prefix trees and five file blobs. `source.py` recreates each object using Git, checks each returned ID, then regenerates and compares the complete witness from just the permitted `commit:path` pairs. No refs, history walks, remote credentials, alternates, or unrelated file bytes. This is intentionally **not** a usable clone; full connectivity checks, traversal of parent commits, and checkout of a tree are not promised.

From the repository root, if the three original commits are already held locally, reproduce the witness byte-for-byte (no fetching):

```sh
set -eu
f=docs/deploy-drafts/gateway-1634/full
python3 -B "$f/audit/source.py" export . | cmp - "$f/audit/source-witness.json"
/usr/bin/python3 -B "$f/audit/test_source.py" -v
```

The tests themselves do not need the original `.git`. They prepare from a standalone set of review files, run `inputs.py plan` and verify the independent plan SHA-256. They also reject missing, modified, or surplus objects.
