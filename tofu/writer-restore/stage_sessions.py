"""Disabled owner-side adapter. Never install this module on the new host."""
from contextlib import contextmanager
from hashlib import sha256
from http.client import HTTPSConnection
import json
import re
import ssl
import time

import stage_bundle as delivery
import stage_custody as custody

require = delivery.require
ACCOUNT = delivery.HOST.split(".")[0]
BUCKET = delivery.PREFIX.split("/")[1]
ENDPOINT = "/client/v4/accounts/" + ACCOUNT + "/r2/temp-access-credentials"


def _unique(pairs):
    data = dict(pairs)
    require(len(pairs) == len(data))
    return data


def _post(token, data):
    require(not HTTPSConnection.debuglevel and re.fullmatch("[A-Za-z0-9_-]{32,256}", token))
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.load_verify_locations(cafile="/etc/ssl/certs/ca-certificates.crt")
    conn = HTTPSConnection("api.cloudflare.com", timeout=5, context=ctx)
    try:
        conn.request("POST", ENDPOINT, data, {"Content-Type": "application/json",
                                              "Authorization": "Bearer " + token})
        response = conn.getresponse()
        require(response.status == 200)
        raw = response.read(16385)
        require(len(raw) <= 16384)
        body = json.loads(raw, object_pairs_hook=_unique)
        require(body["success"] is True and body["errors"] == [])
        result = body["result"]
        require(set(result) == {"accessKeyId", "secretAccessKey", "sessionToken"})
        return result
    finally:
        conn.close()


class Issuer:
    """Private fixed binding. The pre-armed independent ledger owns all cutoff decisions."""

    def __init__(self, window, parent_id, ledger):
        require(type(window) is custody.Window and re.fullmatch("[a-f0-9]{32}", parent_id))
        self.window, self.parent_id, self.ledger = window, parent_id, ledger
        self.used = False

    def current(self, attempt):
        return self.ledger.current(self.window.check(attempt), self.parent_id) is True

    def _mint(self, attempt, actions, ttl, writer=None):
        pin = self.window.check(attempt)
        require(self.current(attempt))
        key = "boot/" + attempt.digest + ".json"
        require(attempt.path == "/" + BUCKET + "/" + key)
        data = json.dumps(dict(bucket=BUCKET, objects=[key], actions=actions,
                               parentAccessKeyId=self.parent_id, ttlSeconds=ttl),
                          sort_keys=True, separators=(",", ":")).encode("ascii")
        # Authorization must atomically consume this exact step before POST.
        # Every ambiguous outcome stays held for independent cutoff.
        with self.ledger.authorize(pin, self.parent_id, data) as token:
            started = int(time.time())
            require(started + ttl + 30 <= self.window.end and self.current(attempt))
            require(token != self.parent_id)
            result = _post(token, data)
            session = delivery.Session(attempt.path, actions, started + ttl,
                                       result["accessKeyId"], result["secretAccessKey"],
                                       result["sessionToken"])
            session.check(attempt.path, actions)
            if writer is not None:
                delivery.check_pair(attempt.path, writer, session)
            fields = session.fields() + (() if writer is None else writer.fields())
            require(token not in fields and self.parent_id not in fields)
            # The next response could alias a previously issued ID to a secret.
            # Never publish a raw provider response field, even for the first step.
            key_fingerprint = sha256(session.key_id.encode("ascii")).hexdigest()
            # The local expiry is conservative for use. External retirement
            # must cover issuance as late as the actual provider response.
            upper = int(time.time()) + 1 + ttl
            require(upper <= self.window.end and self.ledger.issued(
                pin, self.parent_id, data, key_fingerprint, upper) is True)
            require(self.current(attempt))
            return session

    @contextmanager
    def credentials(self, attempt):
        require(not self.used)
        self.used = True
        try:
            writer = self._mint(attempt, delivery.WRITE, 1140)
            reader = self._mint(attempt, delivery.READ, 1100, writer)
            delivery.check_pair(attempt.path, writer, reader)
            require(self.current(attempt) and reader.expires <= writer.expires)
            grant = custody.Grant(attempt, writer.expires, writer, reader)
        except Exception:
            pass
        else:
            yield grant
            return
        raise RuntimeError("Boot credential issue incomplete. Reconcile without retry.")
