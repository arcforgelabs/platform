"""Match the assembled Console against the pinned, passing Core browser jobs.

Do not certify the Worker or release build. Their private billing, database
migrations and deployment bundle differ. The private Node fixtures run separately.
"""
import hashlib
import json


# Reviewed Platform 1dfb8a5a plus the local-only preview assembly change
# against Core ac4f188c. Pin both sides of all
# exceptions, including file modes, generators, private lab fixtures and
# installation constants. The browser specs use synthetic identities and a
# local diagnostics target. Sign-in uses a test support address in the mail
# template and its assertion, and the same Keycloak image and test realm.
# On drift, run the private jobs until the differences have been reviewed.
PINS = {
    "console-browser": "038bb2ce715018d534d18ae875e188281d585ae4deffacb5fb3d1a4f853f7fc9",
    "console-signin": "88a06433eee4c8f03d962b66bb1b456bd6b3ddc93a3093826560287793acf321",
}
ROOT_INPUTS = {".gitattributes", ".npmrc", "package.json", "pnpm-workspace.yaml", "pnpm-lock.yaml"}
REQUIRED = {"ui/package.json", "ui/pnpm-lock.yaml", "ui/pnpm-workspace.yaml", "ui/vite.config.ts",
            "ui/e2e/demo-state.config.ts", "ui/e2e/playwright.config.ts", "ui/e2e/realm-arcforge.json"}


def fingerprint(local, public, shared, lane):
    def extras(tree):
        return {p: item for p, item in tree.items() if item[0] != "040000" and p not in shared and
                (p.startswith("ui/") or p in ROOT_INPUTS or p == "extensions/connector/src/signed-inventory.ts"
                 or (lane == "console-signin" and p.startswith(("tofu/keycloak/", "ansible/roles/keycloak/"))))}
    data = json.dumps([extras(local), extras(public)], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode()).hexdigest()


def matches(local, public, owned):
    shared = {p for p in owned if p.startswith("ui/")}
    if not REQUIRED <= shared:
        return []
    for path in shared:
        item = local.get(path)
        if not item or item[0] not in ("100644", "100755") or item != public.get(path):
            return []
    return [lane for lane, pin in PINS.items() if fingerprint(local, public, shared, lane) == pin]
