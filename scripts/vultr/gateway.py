"""Attended Vultr retirement gateway. Only disposable inventory is admitted."""
from contextlib import closing
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import time

ROOT = Path("/var/lib/platform-operator-journal/samuel-direct-retirement")
LIMIT = 8 << 20


class Hold(ValueError):
    """Safe to display without provider response details."""


def require(ok, message):
    if not ok:
        raise Hold(message)


def unique(items):
    require(len(items) == len(dict(items)), "ambiguous provider response")
    return dict(items)


def request(key, method, path, body=None):
    conn = http.client.HTTPSConnection("api.vultr.com", timeout=5)
    try:
        conn.request(method, "/v2/" + path, json.dumps(body) if body else None,
                     {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
        response = conn.getresponse()
        data = response.read(LIMIT + 1)
        require(len(data) <= LIMIT, "provider response too large")
        if response.status == 404 and method == "GET" and re.fullmatch(
                r"(instances|firewalls)/[a-f0-9-]{36}", path):
            require("not found" in json.loads(data)["error"].lower(), "absence unconfirmed")
            return None
        if method == "DELETE":
            require(response.status == 204, "delete response uncertain")
            return None
        allowed = (200, 201, 202) if method == "POST" else (200,)
        require(response.status in allowed, f"{method} {path.split('/')[0]} HTTP {response.status}")
        return json.loads(data, object_pairs_hook=unique)
    finally:
        conn.close()


def provider_key(approval):
    """Use the installed team-cloud stack owner. A refused switched read stops."""
    helper = approval.load("trial_keys", approval.shelf / "libexec/platform-runner/platform-stack-keys")
    field = "TF_VAR_vultr_api_key"
    values = None
    if os.path.lexists(helper.CONFIG):
        script = approval.trusted(approval.shelf / "sbin/platform-tofu").read_text()
        allowed, = [line[9:-1] for line in script.splitlines() if line.startswith("ALLOWED='")]
        values = helper.keys("apply", "customers", allowed)
    if values is None:
        text = helper.trusted_file("/etc/arcforge/secrets/platform/apply/customers.env", 0, 0o600)
        key, = [line.partition("=")[2] for line in text.splitlines() if line.startswith(field + "=")]
    else:
        key = values[field]
    require(key and key.isascii() and key.isprintable() and not any(c.isspace() for c in key),
            "provider unavailable")
    return key


def execute(core, fixture, approval, started):
    _, batch, step = approval.journal.split("-")
    require(approval.account == ROOT.name, "wrong journal")
    os.umask(0o077)
    key = provider_key(approval)
    native = approval.load("trial_native", approval.shelf / "sbin/platform-ordinary-provider")

    def get(path):
        return request(key, "GET", path)

    def admitted():
        require(approval.approved is not None and approval.admitted_session(native) == approval.session
                and time.monotonic() < approval.trial_deadline, "approval or session changed")

    def post(path, body):
        admitted()
        return request(key, "POST", path, body)

    def delete(path):
        try:
            admitted()
        except Exception:
            # Only this local check proves that no bytes reached the provider.
            raise core.NotSent("server: admission changed before dispatch") from None
        return request(key, "DELETE", path)

    def approve(scope, binding=""):
        approval.trial_scope = scope
        approval.trial_digest = hashlib.sha256((scope + "\n" + binding).encode()).hexdigest()
        approval.authorize("prod-forge-gateway", approval.sha)
        require(approval.approved[1]["preview_sha256"] == approval.trial_digest
                and time.monotonic() < approval.trial_deadline, "approval changed or expired")
        return approval.approved[1]["job"]

    ledger = core.Ledger(ROOT / "trials.sqlite")
    with closing(ledger.db) as db:
        fixture.registry(db)
        core.inventory(db)

        def read(state, evidence):
            require(state.target.box == batch, "wrong inventory")
            fixture.admit(db, state, evidence, approval.sha)
            return core.vultr_snapshot(state, evidence, get, fixture.collection, fixture.check_firewall)

        if step == "check":
            fixture.inspect(db, batch, get, lambda key: core.recover(ledger, key, read))
            return 0
        if step == "setup":
            result = fixture.setup(core, db, batch, approval.sha, "abp", get, post, approve)
        elif step in ("close", "abort"):
            changed = db.execute("SELECT version FROM trial WHERE batch=?", (batch,)).fetchone() != (approval.sha,)
            result = fixture.cleanup(core, db, batch, get, delete, approve, abort=step == "abort",
                                     interrupted=changed or approval.retry_of is not None or approval.trial_failed)
        else:
            result = core.retire(ledger, step, read, delete, approve, "samuel", approval.sha, started, admitted)
        print("Vultr retirement", step, result, flush=True)
        return 0 if result != "pending" else 1
