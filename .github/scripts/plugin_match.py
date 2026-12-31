"""Match only the npm ci/test/build loop against a verified Core matrix job.

The lock controls shared files. Keep reviewed exceptions exact, including
private documentation, separate release checks and the
standalone Bitwarden e2e harness. Re-review any new cross-plugin inputs.
"""

import hashlib
import json
import re

GROUPS = {
    "Test and build (accounts and support)": (
        "flow",
    ),
    "Test and build (desktop and tools)": (
        "bitwarden", "chatwoot", "coordinator", "local-browser", "maintenance", "model-instructions",
    ),
}

# SHA-256 of the private and public unowned inputs at Platform 0e4d0337
# and Core ea10b8c, including modes and paths. Recompute with fingerprint()
# only after reviewing every change for npm input equivalence.
PINS = {
    "bitwarden": "46140ab2489573315f761b6420f1c463fb7a253bf0cbb5d3fbb33b7beefc2521",
    "chatwoot": "4bf072fd7317a0aa617f80010ea997e0860cc448a9afde0a74bb0ddcf7c9f0f7",
    "coordinator": "bee949bd7d0741318d514333d6b1e5551796eecd9b58f6d86eb6c690b11181c4",
    "flow": "2d9d263baa6abbe84263d84e0fd39a7e06eced88541a5471328b332b842ef12a",
    "local-browser": "da91cdb7e101678111a8b5213d430e989394460202beeba2f1bd85f1709431d0",
    "maintenance": "3103a72758456ab46da9d72d7db74c634c05cb9525321c68dea8a171b5b62376",
    "model-instructions": "cef6e3c5033667ee902f968f3696f28426f48132a15b2e973362452e1250038b",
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
    if not {"package.json", "package-lock.json"} <= shared:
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
