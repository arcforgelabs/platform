"""Match only the npm ci/test/build loop against a verified Core matrix job.

The lock controls shared files. Keep reviewed exceptions exact, including
package metadata, private documentation, separate release checks and the
standalone Bitwarden e2e harness. Re-review any new cross-plugin inputs.
"""

import hashlib
import json
import re

GROUPS = {
    "Test and build (review and field work)": (
        "deputy", "field",
    ),
    "Test and build (accounts and support)": (
        "flow",
    ),
    "Test and build (desktop and tools)": (
        "bitwarden", "chatwoot", "coordinator", "local-browser", "maintenance", "model-instructions",
    ),
}

# SHA-256 of the private and public unowned inputs at platform 984747a2
# and Core c370ed2, including modes and paths. Recompute with fingerprint()
# only after reviewing every change for npm input equivalence.
PINS = {
    "bitwarden": "806f1a453e10de5193361ccb0e3b3326b537543b54303531bfe29a39750fa62a",
    "chatwoot": "326924daa6c333ef290c1549dc8f06b4df63edb06880bd29de14b306784b786d",
    "coordinator": "7601e507ffaa02018e4e2130b9deebcac624ea5aec63721bcbf08b6f67b34ca7",
    "deputy": "9443763f7efec8819a1344c846ab600529273981ffa1c62cebbd66ed4eaa5d4c",
    "field": "d553793cba7962ce3cc22655b0e3bdb7687745456e9d258ba9d0b28bc38372cd",
    "flow": "df69d36725f5829a3c155a4f977a5d05c0d7b5613d027c87ccac6e272c50a1a2",
    "local-browser": "64ae284cc3cc793a22a864f78d43e8f4c1668683738929d208d855a777e7081e",
    "maintenance": "e3b044c3a598fc31fe3c07a2b40c4425c6cfc2fe1074258ae038ef404e307521",
    "model-instructions": "798e29b806232dca89545f1b442878ff9a05873b554f1ac4dadecd289b6f548c",
}


def fingerprint(private, public):
    data = json.dumps([private, public], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode()).hexdigest()


def files(tree, prefix):
    return {path[len(prefix):]: item for path, item in tree.items()
            if path.startswith(prefix) and item[0] != "040000"}


def covered(name, local, public, owned):
    prefix = f"extensions/{name}/"
    shared = {p[len(prefix):] for p in owned if p.startswith(prefix)}
    if not shared:
        return False
    private = files(local, prefix)
    upstream = files(public, prefix)
    for path in shared:
        if path not in private or private[path] != upstream.get(path):
            return False
        mode, sha = private.pop(path)
        upstream.pop(path)
        if mode not in ("100644", "100755") or not re.fullmatch("[a-f0-9]{40}", sha):
            return False
    return fingerprint(private, upstream) == PINS[name]


def matches(local, public, owned, group):
    """Return only npm checks covered by this successful Core matrix job."""
    if not public:
        return []
    return [name for name in GROUPS.get(group, ()) if covered(name, local, public, owned)]
