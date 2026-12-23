"""Disabled owner-side parent cutoff. No CLI, credential lookup or gateway grant.

INSTALLATION is private to the existing attended Cloudflare owner process.
Only the fixed expiry methods may be exported to the retirement service.
"""
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import io
import json
import os
import stat
import sys
import re
import secrets
import time

from stage_ledger import canonical, custody, require
from stage_sessions import ACCOUNT, BUCKET

INSTALLATION = None
# Public identity pins require a reviewed installation. They are never supplied
# by a job, a requested nonce or a freshly observed API identity.
PRINCIPAL = GROUP = None
MINT_SHA256 = "6c60fc4072da054c1081e98cf813f1196e9375763e3e482709177eeb931bc2fb"
BASE = "accounts/" + ACCOUNT + "/tokens"
ROLE = "Workers R2 Storage Bucket Item Write"
SCOPE = "com.cloudflare.edge.r2.bucket"
RESOURCE = {SCOPE + "." + ACCOUNT + "_default_" + BUCKET: "*"}


def _quiet():
    # mint-token.die writes provider error messages to stderr before exiting.
    # Verify the dedicated process sink. Never change another thread's streams.
    stream = sys.stderr
    require(stream is sys.__stderr__ and type(stream) is io.TextIOWrapper
            and type(stream.buffer) in (io.BufferedWriter, io.FileIO))
    raw = stream.buffer if type(stream.buffer) is io.FileIO else stream.buffer.raw
    require(type(raw) is io.FileIO and raw.fileno() == stream.fileno() == 2)
    info = os.fstat(2)
    require(stat.S_ISCHR(info.st_mode) and info.st_rdev == os.makedev(1, 3))


def _request(api, *args):
    _quiet()
    try:
        return api.request(*args)
    except SystemExit:
        pass
    raise RuntimeError("Cloudflare owner request incomplete")


def _id(value):
    require(type(value) is str and re.fullmatch("[a-f0-9]{32}", value))
    return value


def _inventory(api):
    # Do not treat a missing result_info or partial page as proof of absence.
    rows = {}
    counts = None
    page = 1
    while True:
        reply = _request(api, "GET", BASE + "?per_page=50&page=" + str(page))
        batch, info = reply["result"], reply["result_info"]
        pages, count = info["total_pages"], info["total_count"]
        require(type(batch) is list and type(pages) is type(count) is int
                and 1 <= page <= pages <= 100 and 0 < count <= 5000
                and info["page"] == page and info["count"] == len(batch)
                and 1 <= len(batch) <= 50 and counts in (None, (pages, count)))
        counts = pages, count
        for row in batch:
            token = _id(row["id"])
            require(token not in rows and type(row["name"]) is str)
            rows[token] = row["name"]
        if page == pages:
            require(len(rows) == count)
            return rows
        page += 1


def _verified(api, principal):
    status = _request(api, "GET", BASE + "/verify")["result"]
    require(status["id"] == principal and status["status"] == "active")


def _body(local, pin):
    groups = _request(local.api, "GET", BASE + "/permission_groups")["result"]
    chosen = [entry for entry in groups if entry["name"] == ROLE]
    require(len(chosen) == 1 and chosen[0]["scopes"] == [SCOPE]
            and chosen[0]["id"] == _id(GROUP))
    name = "writer-2059-" + sha256(canonical([pin, PRINCIPAL])).hexdigest()[:40]
    end = datetime.fromtimestamp(local.window.end, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    _quiet()
    body = local.mint.token_body(name, chosen, [ROLE], [BUCKET], [], end, ACCOUNT, any_ip=True)
    expected = dict(name=name, expires_on=end, policies=[dict(effect="allow", resources=RESOURCE,
                    permission_groups=[dict(id=GROUP)])])
    require(canonical(body) == canonical(expected))
    return expected


def _readback(api, parent, body):
    row = _request(api, "GET", BASE + "/" + parent)["result"]
    require(row["id"] == parent and row["name"] == body["name"] and row["status"] == "active"
            and row.get("not_before") is None and row.get("condition") is None
            and set(row) <= {"id", "name", "expires_on", "policies", "status", "not_before", "condition",
                             "issued_on", "modified_on", "last_used_on", "creator_email_at_creation",
                             "provisioner_id", "provisioner_type", "token_prefix", "token_suffix"})
    # Parse the provider timestamp, rejecting naive, fractional-late and omitted expiry.
    require(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:[.]0+)?(?:Z|[+]00:00)",
                         row["expires_on"])
            and datetime.fromisoformat(row["expires_on"]) == datetime.fromisoformat(body["expires_on"]))
    policy, = row["policies"]
    group, = policy["permission_groups"]
    require(set(policy) <= {"id", "resources", "effect", "permission_groups"}
            and policy["effect"] == "allow" and policy["resources"] == RESOURCE
            and set(group) <= {"id", "name", "scopes"}
            and group["id"] == body["policies"][0]["permission_groups"][0]["id"]
            and group.get("name", ROLE) == ROLE and group.get("scopes", [SCOPE]) == [SCOPE])


class _Expiry:
    def __init__(self, local):
        self.local, self.window, self.attempt = local, local.window, local.attempt
        require(type(self.window) is custody.Window and 1170 <= self.window.end - self.window.start <= 1200
                and sha256(Path(local.mint.__file__).read_bytes()).hexdigest() == MINT_SHA256
                and type(local.api) is local.mint.Api and local.api.account == local.mint.ACCOUNT_ID == ACCOUNT
                and local.api.base == BASE and local.api.curl == local.mint.CURL
                and BUCKET == "arcforge-platform-tfstate-writer-restore"
                and local.observer is not local.source and local.observer is not local.ledger)
        self.api, self.principal = local.api, _id(PRINCIPAL)
        self.pin = self.window.check(self.attempt)
        self.limit = time.monotonic() + self.window.end - time.time()
        self.parent = self.value = None
        self.ledger, self.source, self.observer = local.ledger, local.source, local.observer
        self.sent = self.used = self.active = self.closed = self.done = False

    def _current(self):
        require(not self.closed and self.local is INSTALLATION and self.api is self.local.api
                and self.ledger is self.local.ledger and self.source is self.local.source
                and self.observer is self.local.observer and self.window is self.local.window
                and self.attempt is self.local.attempt and self.api.base == BASE
                and PRINCIPAL == self.principal and self.window.check(self.attempt) == self.pin
                and time.monotonic() < self.limit and self.ledger.current(self.binding) is True)

    def _observe(self, phase, parent):
        nonce = secrets.token_hex(32)
        # Authenticated, separately provisioned observer transport. It must
        # independently obtain inventory, custody and actual denial evidence.
        received = self.observer.read(self.binding, phase, nonce)
        expected = dict(binding=self.binding, phase=phase, nonce=nonce, principal=self.principal,
                        name=self.body["name"], end=self.window.end, parent=parent,
                        inventory_complete=True, external_cutoff=True)
        if phase == "absent":
            expected.update(absent=True, denied=True, drained=True)
        elif phase == "active":
            expected.update(active=True, scope_verified=True)
        else:
            expected.update(absent=True, reserved=True)
        require(canonical(received) == canonical(expected))

    def issue(self):
        require(not self.sent and not self.closed and self.local is INSTALLATION)
        _verified(self.api, self.principal)
        self.body = _body(self.local, self.pin)
        self.before = _inventory(self.api)
        require(self.principal in self.before and self.body["name"] not in self.before.values())
        request = dict(pin=self.pin, principal=self.principal, account=ACCOUNT, body=self.body,
                       baseline=sorted(self.before), end=self.window.end)
        self.binding = sha256(canonical(request)).hexdigest()
        require(self.ledger.reserve(self.pin, self.binding, canonical(request)) is True)
        self._observe("reserved", None)
        self._current()
        require(not self.sent and time.time() + 1170 <= self.window.end)
        self.sent = True
        created = _request(self.api, "POST", BASE, json.loads(canonical(self.body)))["result"]
        parent = _id(created["id"])
        require(parent not in self.before)
        self.parent = parent
        require(self.ledger.received(self.binding, parent) is True)
        self._current()
        _readback(self.api, parent, self.body)
        value = created["value"]
        require(type(value) is str and re.fullmatch("[A-Za-z0-9_-]{32,200}", value))
        # Verify the returned bearer itself belongs to the independently read ID.
        _quiet()
        check = self.local.mint.Api(value)
        try:
            _verified(check, parent)
        finally:
            check.close()
        self._observe("active", parent)
        self._current()
        self.value = value

    def _exact(self, pin, parent, end):
        require(type(end) is int and (pin, parent, end) == (self.pin, self.parent, self.window.end)
                and self.parent is not None)

    def arm(self, pin, parent, end):
        self._exact(pin, parent, end)
        self._current()
        require(not self.used and self.value is not None)
        self.used = True
        try:
            _readback(self.api, parent, self.body)
            self._current()
            require(self.source.seal_once(self.binding, pin, parent, end, self.value) is True)
        finally:
            self.value = None
        self.active = True
        return self.armed(pin, parent, end)

    def armed(self, pin, parent, end):
        try:
            self._exact(pin, parent, end)
            self._current()
            require(self.active and self.used and self.value is None and self.source.current(self.binding) is True)
            return True
        except BaseException:
            self.active = False
            raise

    def retire(self, pin, parent, end):
        self._exact(pin, parent, end)
        self.close()
        return self.done

    def _revoke(self):
        found = _inventory(self.api)
        matches = [key for key in found if found[key] == self.body["name"] and key not in self.before]
        require(len(matches) == 1)
        candidate, = matches
        require(self.parent in (None, candidate))
        self.parent = candidate
        # No delete by caller-supplied ID, name alone or ambiguous ownership.
        require(self.api.base == BASE and self.api.account == ACCOUNT and candidate != self.principal
                and self.ledger.revoke_once(self.binding, candidate) is True)
        try:
            reply = _request(self.api, "DELETE", BASE + "/" + candidate)
            require(reply["result"]["id"] == candidate)
        finally:
            after = _inventory(self.api)
            require(candidate not in after and self.body["name"] not in after.values())

    def close(self):
        require(not self.closed)
        self.closed, self.value = True, None
        if not self.sent:
            return
        try:
            try:
                require(self.ledger.stop(self.binding) is True)
            finally:
                require(self.source.drain(self.binding) is True)
        finally:
            try:
                self._revoke()
            finally:
                self._observe("absent", self.parent)
        require(self.ledger.closed(self.binding, self.parent) is True)
        self.done = self.active
        self.active = False


def provision():
    """Attended owner process only. No token, actor or request parameters."""
    _quiet()
    local = INSTALLATION
    require(local is not None)
    expiry = _Expiry(local)
    try:
        try:
            expiry.issue()
            # Export only the three expiry methods through authenticated IPC.
            require(local.serve(expiry.pin, expiry.parent, expiry) is True and expiry.done)
        finally:
            if not expiry.closed:
                expiry.close()
        return True
    except (Exception, SystemExit):
        pass
    raise RuntimeError("Recovery parent unresolved. Reconcile without replay.")
