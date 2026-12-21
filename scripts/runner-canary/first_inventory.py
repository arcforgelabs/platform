"""Read metadata only. Run before any grant under the exclusive owner lock.

No secrets engine reads. No identifiers, policy contents or accessors in the
receipt. Non-enumerable batch tokens require a separate prior issuance check.
"""
from fnmatch import fnmatchcase
import re
from time import monotonic
from uuid import UUID

from install_service import require


def inspect(request, names, github, run, *, pilot_staff=False):
    deadline = monotonic() + 35
    counts = {}
    names = set(names)
    require(len(names) == 5 and all(re.fullmatch("[a-z0-9-]+", name) for name in names))

    def read(method, path, body=None):
        require(monotonic() < deadline)
        status, result = request(method, path, body)
        if method == "LIST" and status == 404 and result == {"errors": []}:
            return {"keys": []}
        require(status == 200 and isinstance(result.get("data"), dict)
                and not result.get("warnings") and not result.get("errors"))
        return result["data"]

    def keys(path, kind):
        result = read("LIST", path)
        require(set(result) <= {"keys", "key_info"})
        entries = result["keys"]
        require(type(entries) is list and len(entries) == len(set(entries)) <= 512)
        require(all(isinstance(key, str) and re.fullmatch("[a-zA-Z0-9_-]{1,256}", key)
                    for key in entries))
        counts[kind] = counts.get(kind, 0) + len(entries)
        return entries

    def check(data, fields):
        require(any(field in data for field in fields))
        for field in fields:
            values = data.get(field)
            if values is None:
                continue
            require(type(values) is list)
            for item in values:
                require(isinstance(item, str) and re.fullmatch("[a-zA-Z0-9.*_-]+", item))
                require(not any(fnmatchcase(name, item.lower()) for name in names))
        require(not data.get("token_policies_template_claims"))

    mounts = read("GET", "sys/auth")
    require(mounts["token/"]["type"] == "token" and mounts[github + "/"]["type"] == "jwt")
    github_accessor = mounts[github + "/"]["accessor"]
    require(isinstance(github_accessor, str) and github_accessor)
    require(names.isdisjoint(name.lower() for name in keys("sys/policies/acl", "policies")))
    for route, mount in mounts.items():
        require(re.fullmatch("[a-zA-Z0-9_-]+/", route))
        kind = mount["type"]
        if route == "token/":
            continue
        dedicated = pilot_staff and route == "oidc-runner-canary/" and kind == "oidc"
        require((kind in ("cert", "jwt") or dedicated) and not mount.get("local"))
        path = "auth/" + route + ("certs" if kind == "cert" else "role")
        for key in keys(path, kind):
            check(read("GET", path + "/" + key), ("token_policies", "policies"))
    for key in keys("auth/token/roles", "roles"):
        role = read("GET", "auth/token/roles/" + key)
        check(role, ("allowed_policies", "allowed_policies_glob"))
    for kind in ("entity", "group", "entity-alias", "group-alias"):
        path = "identity/" + kind + "/id"
        for key in keys(path, kind):
            require(str(UUID(key)) == key)
            row = read("GET", path + "/" + key)
            require(row["id"] == key)
            if kind.endswith("-alias"):
                require(row["mount_accessor"] != github_accessor or
                        (kind == "entity-alias" and row["name"] != run))
            else:
                check(row, ("policies",))
    roots = 0
    for accessor in keys("auth/token/accessors", "tokens"):
        token = read("POST", "auth/token/lookup-accessor", {"accessor": accessor})
        require(token["accessor"] == accessor and isinstance(token["policies"], list))
        check(token, ("policies", "identity_policies"))
        roots += int("root" in token["policies"])
    require(roots == 1 and monotonic() < deadline)
    return counts
