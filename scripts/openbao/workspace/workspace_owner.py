"""Production transport and one-shot journal for the Workspace owner.

The caller is the authenticated owner. It holds the exclusive OpenBao lock,
verifies the private order and supplies a short-lived, purpose-bound session.
There is deliberately no CLI or ambient credential lookup.
"""
import fcntl
import hashlib
import hmac
import json
import os
import re
import stat
import time
from http.client import HTTPSConnection
from pathlib import Path

import workspace_pilot as pilot
from workspace_pilot import require

STATE = Path("/var/lib/platform-openbao/workspace-2847")
CONFIG = pilot.ROOT + "/config"
ROLES = pilot.ROOT + "/role"
READ = {"sys/auth", CONFIG, pilot.ROLE}
WRITE = {pilot.ENABLE, CONFIG, pilot.ROLE}
HOSTS = {i: "prod-forge-openbao" + ("" if i == 1 else f"-{i}") + ".tail652898.ts.net"
         for i in range(1, 6)}


def digest(value):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(b"arcforge/2847/workspace/v1\n" + raw).hexdigest()


def window(order):
    start, end = order["start"], order["end"]
    require(type(start) is int and type(end) is int and start <= time.time() < end <= start + 300)


class Client:
    def __init__(self, order, session):
        require(type(order["node"]) is int and order["node"] in HOSTS)
        require(type(session) is str and re.fullmatch(r"[A-Za-z0-9._-]{10,4096}", session))
        self.order = order
        self.session = session

    def _request(self, method, path, body=None):
        window(self.order)
        conn = HTTPSConnection(HOSTS[self.order["node"]], 8200, timeout=5)
        try:
            headers = {"Content-Type": "application/json", "X-Vault-No-Request-Forwarding": "1"}
            if path != "sys/health":
                headers["X-Vault-Token"] = self.session
            conn.request(method, "/v1/" + path, json.dumps(body) if body is not None else None, headers)
            response = conn.getresponse()
            raw = response.read(1048577)
            require(len(raw) <= 1048576)
            if method in ("GET", "LIST"):
                require(response.status == 200)
                data = json.loads(raw)
                require(type(data) is dict and not data.get("errors"))
                return data if path == "sys/health" else data["data"]
            require(response.status == 204 and not raw)
        finally:
            conn.close()

    def healthy(self):
        data = self._request("GET", "sys/health")
        require(data["initialized"] is True and data["sealed"] is False
                and data["standby"] is False and data["version"] == "2.7.4"
                and digest(data["cluster_id"]) == self.order["cluster"])

    def read(self, path):
        require(path in READ)
        return self._request("GET", path)

    def list(self, path):
        require(path == ROLES)
        return self._request("LIST", path)["keys"]

    def write(self, path, body):
        require(self.order["action"] == "install" and path in WRITE)
        self.healthy()
        self._request("POST", path, body)

    def delete(self, path):
        require(self.order["action"] == "withdraw" and path == pilot.ENABLE)
        self.healthy()
        self._request("DELETE", path)


class Journal:
    def __init__(self, directory, order):
        self.directory = directory
        self.order = order

    def _save(self, name, value):
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                     0o600, dir_fd=self.directory)
        with os.fdopen(fd, "w") as stream:
            json.dump(value, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.fsync(self.directory)

    def _check(self, name, value):
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=self.directory)
        with os.fdopen(fd, "r") as stream:
            info = os.fstat(fd)
            require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == os.geteuid()
                    and info.st_mode & 0o077 == 0 and info.st_size <= 1024)
            require(json.load(stream) == value)

    def begin(self, *pins):
        require(self.order["action"] == "install" and digest(pins) == self.order["pins"])
        self._save("begun", digest(self.order))

    def record_mount(self, identity):
        self._check("begun", digest(self.order))
        self._save("mount", digest([digest(self.order), identity]))
        self._save("rollback", [digest(self.order), digest(identity)])

    def configured(self, identity):
        self._check("mount", digest([digest(self.order), identity]))
        self._check("rollback", [digest(self.order), digest(identity)])
        self._save("configured", digest(self.order))

    def authorize_removal(self, identity):
        require(self.order["action"] == "withdraw")
        self._check("begun", self.order["installation"])
        self._check("mount", digest([self.order["installation"], identity]))
        require(digest(identity) == self.order["identity"])
        self._save("withdrawing", digest(self.order))

    def removed(self, identity):
        self._check("withdrawing", digest(self.order))
        require(digest(identity) == self.order["identity"])
        self._save("removed", digest(self.order))


def execute(order, *, approved_digest, release, session, inputs=None):
    """Only call after admission of this exact release, action and private plan."""
    require(os.geteuid() == 0 and re.fullmatch("[0-9a-f]{40}", release))
    require(hmac.compare_digest(digest(order), approved_digest) and order["source"] == release)
    require(order["issue"] == 2847 and order["action"] in ("install", "withdraw"))
    require(re.fullmatch("[0-9a-f]{64}", order["group_record"]))
    window(order)
    directory = os.open(STATE, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
    try:
        info = os.fstat(directory)
        require(info.st_uid == 0 and info.st_mode & 0o077 == 0)
        fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
        api = Client(order, session)
        journal = Journal(directory, order)
        api.healthy()
        if order["action"] == "install":
            require(type(inputs) is dict and digest(inputs) == order["package"])
            require(not os.listdir(directory))
            pilot.install(api, journal, **inputs)
        else:
            require(inputs is None)
            pilot.withdraw(api, journal)
    finally:
        os.close(directory)
