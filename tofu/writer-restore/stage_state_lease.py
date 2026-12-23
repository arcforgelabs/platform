"""Disabled one-use broker context. No command, credential file or network endpoint."""
from contextlib import contextmanager
from hashlib import sha256
from http.client import HTTPSConnection
import json
import os
from pathlib import Path
import re
import ssl
from types import SimpleNamespace
import time

import stage_provider as provider
import stage_parent as proof
from xml.etree import ElementTree
from stage_ledger import canonical, require

INSTALLATION = None
_BUCKET = "arcforge-platform-tfstate-writer-restore"
_OBJECTS = ("terraform.tfstate", "terraform.tfstate.tflock")
_VERIFY = "/client/v4/accounts/" + provider.ACCOUNT + "/tokens/verify"


def _unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs))
    return result


def _account_reply(status, data, key, *, revoked):
    row = json.loads(data.decode("utf-8"), object_pairs_hook=_unique)
    require(type(row) is dict and set(row) <= {"success", "result", "messages", "errors"})
    if revoked:
        # Explicit invalid-token response only. Generic 4xx, loss of permission,
        # malformed requests, timeout, expiry or disabled are never proof.
        require(status in (400, 401, 403) and row["success"] is False
                and row.get("result") is None and row.get("messages", []) == []
                and canonical(row["errors"]) == canonical([{"code": 1000, "message": "Invalid API Token"}]))
    else:
        require(status == 200 and row["success"] is True and row["errors"] == []
                and row["result"]["id"] == key and row["result"]["status"] == "active")
    return True


def _verify_account(raw, key, *, revoked):
    # The same broker-held API bearer, never the derived S3 secret or mint API.
    # A failed request cannot be retried or leak its exception to the caller.
    try:
        require(not HTTPSConnection.debuglevel and re.fullmatch("[A-Za-z0-9_-]{32,200}", raw))
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.load_verify_locations(cafile="/etc/ssl/certs/ca-certificates.crt")
        connection = HTTPSConnection("api.cloudflare.com", timeout=5, context=ctx)
        try:
            connection.request("GET", _VERIFY, headers={"Authorization": "Bearer " + raw,
                                                        "Cache-Control": "no-store"})
            response = connection.getresponse()
            data = response.read(8193)
            require(len(data) <= 8192)
            return _account_reply(response.status, data, key, revoked=revoked)
        finally:
            connection.close()
    except Exception:
        return False


def _lock_probe(pins, raw, key, *, revoked):
    # Only the exact lock. No state download, list, file mutation or redirect.
    try:
        path = "/" + _BUCKET + "/" + _OBJECTS[1]
        query, headers, expiry = proof._prepare(path, key, raw, pins.window.end)
        require(time.time() < expiry and time.monotonic_ns() < pins.deadline_ns)
        status, _, _, body = proof.delivery._request("GET", path + "?" + query, headers, None)
        expected, code = (403, "InvalidAccessKeyId") if revoked else (404, "NoSuchKey")
        require(status == expected and len(body) <= 8192 and b"<!" not in body
                and time.time() < expiry and time.monotonic_ns() < pins.deadline_ns)
        root = ElementTree.fromstring(body.decode("utf-8"))
        codes = root.findall("Code")
        return (root.tag == "Error" and len(codes) == 1
                and not len(codes[0]) and codes[0].text == code)
    except Exception:
        return False


def _check(pins, pin, api, gate):
    require(INSTALLATION is gate and gate is not None and pins.broker.pid == os.getpid()
            and pins.broker.uid > 0 and os.getresuid() == (pins.broker.uid,) * 3
            and os.getresgid() == (pins.broker.gid,) * 3 and not os.getgroups()
            and pins.window.check(pins.attempt) == pin
            and time.monotonic_ns() < pins.deadline_ns
            and api.base == provider.BASE and api.account == provider.ACCOUNT
            and provider.BUCKET == _BUCKET and gate.current(pin) is True)
    pins.broker.alive()


def _prepare(pins, mint, api, gate, pin):
    require(gate is not api and gate is not mint and all(callable(getattr(gate, name, None))
            for name in ("arm_once", "claim_post", "received", "owned", "claim_delivery",
                         "drained", "claim_delete", "denied"))
            and 1170 <= pins.window.end - pins.window.start <= 1200
            and sha256(Path(mint.__file__).read_bytes()).hexdigest() == provider.MINT_SHA256
            and type(api) is mint.Api and api.curl == mint.CURL and mint.ACCOUNT_ID == provider.ACCOUNT)
    principal = provider._id(provider.PRINCIPAL)
    provider._verified(api, principal)
    # Same reviewed bucket policy, different name domain and durable claim.
    seed = sha256(canonical(["state-lock-2059", pin])).hexdigest()
    body = provider._body(SimpleNamespace(mint=mint, api=api, window=pins.window), seed)
    before = provider._inventory(api, lambda: _check(pins, pin, api, gate))
    boot = "writer-2059-" + sha256(canonical([pin, principal])).hexdigest()[:40]
    require(principal in before and boot != body["name"] and boot not in before.values()
            and body["name"] not in before.values())
    request = canonical(dict(pin=pin, account=provider.ACCOUNT, principal=principal,
                             baseline=sha256(canonical(before)).hexdigest(), body=body,
                             objects=list(_OBJECTS), end=pins.window.end))
    binding = sha256(request).hexdigest()
    require(gate.arm_once(binding, request) is True)
    return before, body, binding


def _retire(pins, pin, api, gate, binding, before, body, key, raw, active):
    # On an uncertain boot withdrawal no second inventory mutation is allowed.
    # The independent expiry owner retains the original one-shot cleanup claim.
    require(gate.drained(binding, key) is True)
    _check(pins, pin, api, gate)
    require(provider._inventory(api, lambda: _check(pins, pin, api, gate))
            == {**before, key: body["name"]})
    provider._readback(api, key, body)
    _check(pins, pin, api, gate)
    require(gate.claim_delete(binding, key) is True)
    _check(pins, pin, api, gate)
    reply = provider._request(api, "DELETE", provider.BASE + "/" + key)
    require(reply["result"]["id"] == key)
    require(provider._inventory(api, lambda: _check(pins, pin, api, gate)) == before)
    _check(pins, pin, api, gate)
    require(active is True)
    account_denied = _verify_account(raw, key, revoked=True)
    storage_denied = _lock_probe(pins, raw, key, revoked=True)
    require(account_denied is True and storage_denied is True)
    _check(pins, pin, api, gate)
    require(gate.denied(binding, key) is True)


@contextmanager
def lease(pins, mint, api):
    """Inside the isolated broker only. Keep the whole boot lifecycle inside yield."""
    gate = INSTALLATION
    pin = pins.window.check(pins.attempt)
    _check(pins, pin, api, gate)
    outer = provider._BROKER_END.get()
    limit = pins.deadline_ns if outer is None else min(outer, pins.deadline_ns)
    budget = provider._BROKER_END.set(limit)
    try:
        before, body, binding = _prepare(pins, mint, api, gate, pin)
        _check(pins, pin, api, gate)
        require(time.time() + 1170 <= pins.window.end and gate.claim_post(binding) is True)
        _check(pins, pin, api, gate)
        result = provider._request(api, "POST", provider.BASE, body)["result"]
        key = provider._id(result["id"])
        require(key not in before and gate.received(binding, key) is True)
        raw, active = None, False
        try:
            _check(pins, pin, api, gate)
            provider._readback(api, key, body)
            require(provider._inventory(api, lambda: _check(pins, pin, api, gate))
                    == {**before, key: body["name"]})
            require(gate.owned(binding, key) is True)
            raw = result.pop("value")
            require(type(raw) is str and re.fullmatch("[A-Za-z0-9_-]{32,200}", raw))
            active = (_verify_account(raw, key, revoked=False) is True
                      and _lock_probe(pins, raw, key, revoked=False) is True)
            require(active is True)
            secret = sha256(raw.encode("ascii")).hexdigest()
            del result
            require(gate.claim_delivery(binding, key) is True)
            _check(pins, pin, api, gate)
            require(time.time() + 1170 <= pins.window.end)
            yield key, secret
        finally:
            try:
                _retire(pins, pin, api, gate, binding, before, body, key, raw, active)
            finally:
                del raw
    finally:
        provider._BROKER_END.reset(budget)
