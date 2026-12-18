"""One-shot, direct OpenBao adapter. Uses only pre-enrolled, finite identities."""
from contextlib import contextmanager
import fcntl
from hashlib import sha256
from http.client import HTTPSConnection
import json
import os
from pathlib import Path
import stat
import time
from uuid import UUID

from first_install import install, policies
from writer_release import PILOT

NODES = {i: "prod-forge-openbao" + ("" if i == 1 else f"-{i}") + ".tail652898.ts.net"
         for i in range(1, 6)}
STATE = Path("/var/lib/runner-policy-install")
ROLES = ("runner-pilot-installer", "runner-pilot-inspector")
QUALIFIED_VERSION = "2.7.4"


def require(ok):
    if not ok:
        raise RuntimeError("Policy installation refused")


def api(node, method, path, token, body=None):
    # No redirects, proxy settings, retries, or configurable destination.
    require(type(node) is int and node in NODES)
    conn = HTTPSConnection(NODES[node], 8200, timeout=5)
    try:
        headers = {"Content-Type": "application/json"}
        if token:
            headers["X-Vault-Token"] = token
        conn.request(method, "/v1/" + path, json.dumps(body) if body is not None else None, headers)
        response = conn.getresponse()
        raw = response.read(65537)
        require(len(raw) <= 65536)
        return response.status, json.loads(raw) if raw else None
    finally:
        conn.close()


def record(directory, name, data):
    fd = os.open(directory / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as out:
        json.dump(data, out, sort_keys=True)
        out.flush()
        os.fsync(out.fileno())
    parent = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(parent)
    finally:
        os.close(parent)


def release_digest():
    base = Path(__file__).resolve().parent
    files = ("install_service.py", "first_install.py", "writer_release.py",
             "openbao/approver.hcl", "openbao/requester.hcl.tmpl")
    return sha256(b"".join(sha256((base / name).read_bytes()).digest() for name in files)).hexdigest()


class Service:
    def __init__(self, plan, credentials):
        self.plan = plan
        self.node = plan["node"]
        self.credentials = credentials
        self.rules = policies()
        self.reserved = False

    def current(self):
        p = self.plan
        require(type(p["start"]) is int and type(p["end"]) is int
                and p["start"] <= time.time() < p["end"] <= p["start"] + 300)

    def healthy(self):
        self.current()
        status, data = api(self.node, "GET", "sys/health", None)
        require(status == 200 and data.get("version") == QUALIFIED_VERSION
                and data["initialized"] is True and data["sealed"] is False
                and data["standby"] is False and data["cluster_id"] == self.plan["cluster"]
                and abs(data["server_time_utc"] - time.time()) < 10)

    @contextmanager
    def exclusive(self, target, pilot):
        p = self.plan
        require(set(p) == {"start", "end", "node", "cluster", "target", "grant", "digests", "writer",
                           "reader", "deploy", "release"})
        require(p["release"] == release_digest())
        require(target == p["target"] == "prod-forge-openbao" and pilot == p["grant"] == PILOT)
        require(type(p["deploy"]) is int and p["deploy"] > 0 and p["writer"] != p["reader"])
        for key in ("cluster", "writer", "reader"):
            require(UUID(p[key]).int and str(UUID(p[key])) == p[key])
        require(p["digests"] == {k: sha256(v.encode()).hexdigest() for k, v in self.rules.items()})
        with (STATE / "lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            for name in ("reserved", "verified"):
                require(not os.path.lexists(STATE / name))
            self.healthy()
            yield
            self.healthy()
            record(STATE, "verified", {"grant": PILOT, "deploy": p["deploy"],
                                       "node": self.node, "cluster": p["cluster"], "digests": p["digests"],
                                       "result": "policy readback only"})

    def identity(self, role):
        self.current()
        token = self.credentials[role]
        status, result = api(self.node, "GET", "auth/token/lookup-self", token)
        require(status == 200)
        data = result["data"]
        entity = self.plan["writer" if role == ROLES[0] else "reader"]
        require(data["entity_id"] == entity and data["policies"] == [role]
                and not data.get("identity_policies") and data.get("period", 0) == 0
                and data["type"] == "service" and 0 < data["ttl"] <= data["explicit_max_ttl"] <= 300
                and self.plan["start"] <= data["creation_time"]
                and data["creation_time"] + data["explicit_max_ttl"] <= self.plan["end"])
        return entity

    def verified_entities(self):
        require(self.credentials[ROLES[0]] != self.credentials[ROLES[1]])
        return tuple(self.identity(role) for role in ROLES)

    def capabilities(self, entity, path):
        require(path in self.rules)
        role = ROLES[0] if entity == self.plan["writer"] else ROLES[1]
        require(entity == self.identity(role))
        status, result = api(self.node, "POST", "sys/capabilities-self", self.credentials[role],
                             {"paths": list(self.rules)})
        require(status == 200)
        return set(result["data"][path])

    def read_policy(self, entity, path):
        require(path in self.rules and entity == self.identity(ROLES[1]))
        status, result = api(self.node, "GET", path, self.credentials[ROLES[1]])
        if status == 404 and result == {"errors": []}:
            return None
        require(status == 200)
        data = result["data"]
        require(data["name"] == path.split("/")[-1] and data["version"] == 1
                and data["allow_slashes_in_identity_templates"] is False
                and data["allow_wildcards_in_identity_templates"] is False
                and isinstance(data["policy"], str))
        return data["policy"]

    def reserve(self, grant, digests):
        require(grant == PILOT and digests == self.plan["digests"])
        self.healthy()
        record(STATE, "reserved", {key: self.plan[key] for key in ("node", "cluster", "deploy", "release",
                                                                   "grant", "digests", "start", "end")})
        self.reserved = True
        return True

    def put_policy(self, entity, path, text):
        require(self.reserved and self.rules[path] == text and entity == self.identity(ROLES[0]))
        self.healthy()
        self.current()
        status, result = api(self.node, "POST", path, self.credentials[ROLES[0]], {"cas": 0, "policy": text})
        return status == 204 and result is None


def state_directory(public, private):
    directory = public.resolve(strict=True)
    require(directory in (public, private))
    info = directory.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid() and not info.st_mode & 0o077)
    return directory


def main():
    global STATE
    require(os.geteuid() != 0)
    STATE = state_directory(STATE, Path("/var/lib/private/runner-policy-install"))
    source = Path(os.environ["CREDENTIALS_DIRECTORY"])
    plan = json.loads((source / "plan").read_bytes())
    credentials = {role: (source / role).read_text().strip() for role in ROLES}
    require(all(credentials.values()))
    install(Service(plan, credentials))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise SystemExit("Installation unconfirmed. Reconcile the private record before continuing.") from None
    print("Both policy texts verified. Session closure requires independent evidence.")
