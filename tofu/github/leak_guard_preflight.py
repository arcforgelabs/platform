"""Read only the Platform leak-guard environment and deployment policies."""
import json
import os
import sys
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

BASE = "https://api.github.com/repos/arcforgelabs/platform/environments"
ENV = BASE + "/leak-guard"

class Refused(ValueError):
    pass

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def unique_keys(pairs):
    items = dict(pairs)
    if len(items) != len(pairs):
        raise Refused("duplicate GitHub JSON key")
    return items


def fetcher(token):
    if not token:
        raise Refused("missing admitted GitHub App credential")
    opener = build_opener(ProxyHandler({}), NoRedirect)

    def get(url):
        with opener.open(Request(url, method="GET", headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }), timeout=10) as response:
            if response.status != 200:
                raise Refused("unexpected GitHub status")
            data = response.read(1024 * 1024 + 1)
            if len(data) > 1024 * 1024:
                raise Refused("GitHub response exceeds limit")
            return json.loads(data, object_pairs_hook=unique_keys)
    return get

def inventory(get, url, key, identify):
    seen = set()
    expected_total = None
    for page in range(1, 21):
        data = get(f"{url}?per_page=100&page={page}")
        total, rows = data["total_count"], data[key]
        if type(total) is not int or total < 0 or (expected_total is not None and total != expected_total):
            raise Refused("inconsistent GitHub inventory count")
        if not isinstance(rows, list) or len(rows) != min(100, total - len(seen)):
            raise Refused("incomplete GitHub inventory")
        expected_total = total
        for row in rows:
            name = identify(row)
            if name in seen:
                raise Refused("duplicate GitHub inventory entry")
            seen.add(name)
        if len(seen) == total:
            return seen
    raise Refused("GitHub inventory exceeds page limit")

def environment_name(row):
    name = row["name"]
    if not isinstance(name, str) or not name:
        raise Refused("invalid GitHub environment name")
    return name.casefold()

def policy_identity(row):
    name, kind = row["name"], row["type"]
    if not isinstance(name, str) or not name or kind not in {"branch", "tag"}:
        raise Refused("invalid GitHub rule")
    return kind, name

def require_empty_default(env):
    if (environment_name(env) != "leak-guard"
            or env.get("can_admins_bypass") is not True
            or env.get("protection_rules") != []
            or "deployment_branch_policy" not in env
            or env["deployment_branch_policy"] is not None
            or env.get("wait_timer") is not None
            or env.get("prevent_self_review") is not None):
        raise Refused("leak-guard is not the empty workflow default")

def empty_default(get):
    env = get(ENV)
    require_empty_default(env)
    # GitHub returns 404 for the policy-list endpoint when the environment
    # affirmatively has no branch policy. Do not reinterpret any HTTP error
    # as absence: skip that endpoint only for the exact null-policy default.
    # Re-read the exact object before returning so a concurrent change (or
    # delete/recreate with another id) cannot silently become an adoption.
    current = get(ENV)
    require_empty_default(current)
    if current != env:
        raise Refused("leak-guard changed during empty-default preflight")

def check(get, mode):
    if mode == "fresh":
        if "leak-guard" in inventory(get, BASE, "environments", environment_name):
            # A workflow that names the environment can create this empty
            # default before the cut. Adopt only that exact object.
            empty_default(get)
        return
    if mode not in {"resume", "verify"}:
        raise Refused("invalid fixed preflight mode")
    env = get(ENV)
    # GitHub can return a built-in branch-policy marker in addition to the
    # custom rules, which the separate paginated endpoint lists.
    protection = env["protection_rules"]
    if not isinstance(protection, list) or len(protection) > 1 or any(
        rule["type"] != "branch_policy" for rule in protection
    ):
        raise Refused("unexpected built-in protection rule")
    policy = env["deployment_branch_policy"]
    if (environment_name(env) != "leak-guard"
            or env["can_admins_bypass"] is not False
            or not isinstance(policy, dict)
            or policy.keys() != {"protected_branches", "custom_branch_policies"}
            or policy["protected_branches"] is not False
            or policy["custom_branch_policies"] is not True):
        raise Refused("unexpected leak-guard environment settings")
    rules = inventory(get, ENV + "/deployment-branch-policies", "branch_policies", policy_identity)
    if rules != ({("branch", "main")} if mode == "verify" else set()):
        raise Refused("unexpected branch or tag rule")

if __name__ == "__main__":
    try:
        if len(sys.argv) != 2:
            raise Refused("expected one preflight mode")
        check(fetcher(os.environ.get("GITHUB_TOKEN")), sys.argv[1])
    except Refused as exc:
        sys.exit(f"leak-guard preflight refused: {exc}")
    except (OSError, ValueError, KeyError, TypeError):
        sys.exit("leak-guard preflight refused: could not verify the exact live state with the admitted App")
    print("leak-guard: verified", sys.argv[1])
