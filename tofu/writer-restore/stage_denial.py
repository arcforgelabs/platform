"""One recovery object only. No CLI, credential store or caller-supplied URL."""
from contextlib import contextmanager
from hashlib import sha256
import re
import secrets
import time
from xml.etree import ElementTree

import stage_bundle as delivery
from stage_ledger import require


def _get(session, challenge):
    from botocore.auth import S3SigV4Auth
    from botocore.awsrequest import AWSRequest
    from botocore.credentials import Credentials
    require(not delivery.HTTPSConnection.debuglevel
            and not delivery.logging.getLogger("botocore.auth").isEnabledFor(delivery.logging.DEBUG))
    request = AWSRequest(method="GET", url="https://" + delivery.HOST + session.path,
                         headers={"x-writer-probe": challenge, "Cache-Control": "no-store"})
    S3SigV4Auth(Credentials(*session.fields()), "s3", "auto").add_auth(request)
    status, _, _, body = delivery._request("GET", session.path, dict(request.headers), None)
    require(status in (403, 404) and len(body) <= 8192 and b"<!" not in body)
    error = ElementTree.fromstring(body.decode("utf-8"))
    codes = error.findall("Code")
    require(error.tag == "Error" and len(codes) == 1 and not len(codes[0]))
    return status, codes[0].text


class Probes:
    """Issuer memory only. Never expose signing, URL selection or raw responses."""
    def __init__(self, window, attempt, parent, issuer):
        self.pin = window.check(attempt)
        self.window, self.attempt, self.parent = window, attempt, parent
        self.issuer = issuer
        self.pair = None
        self.used = False

    @contextmanager
    def credentials(self, attempt):
        require(attempt == self.attempt and not self.used and self.pair is None)
        with self.issuer.credentials(attempt) as grant:
            require(grant.attempt == attempt and self.window.check(attempt) == self.pin)
            pair = (grant.writer, grant.reader)
            delivery.check_pair(attempt.path, *pair)
            # Before any PUT, both identities must authenticate to this exact
            # unoccupied object. A generic 404 is never sufficient.
            for session in pair:
                require(_get(session, secrets.token_hex(32)) == (404, "NoSuchKey"))
            require(self.issuer.current(attempt) is True and not self.used)
            self.pair = pair
            yield grant

    def denied(self, pin, parent, first, second, nonce):
        require(not self.used)
        self.used = True
        pair, self.pair = self.pair, None
        require(pair and self.pin == pin == self.window.check(self.attempt)
                and self.parent == parent and re.fullmatch("[0-9a-f]{64}", nonce)
                and (first, second) == tuple(sha256(s.key_id.encode("ascii")).hexdigest() for s in pair))
        delivery.check_pair(self.attempt.path, *pair)
        results = []
        for session in pair:
            try:
                session.check(self.attempt.path, session.actions)
                status, code = _get(session, nonce)
                results.append(status == 403 and code in ("AccessDenied", "InvalidAccessKeyId"))
            except Exception:
                results.append(False)
        delivery.check_pair(self.attempt.path, *pair)
        return self.window.check(self.attempt) == pin and results == [True, True]


class Observer:
    """Watch-side only. Require independent complete parent reconciliation first."""
    def __init__(self, monitor, remote):
        self.monitor, self.remote = monitor, remote

    def denied(self, pin, parent, receipts):
        watch = self.monitor
        ledger = watch.ledger
        require(pin == ledger.pin and parent == watch.parent == ledger.parent)
        with ledger.lock:
            ledger._check()
            # The independent owner-loss path must finish withdrawal first.
            require("deleted" in ledger.records and "closed" in ledger.records)
            watch._inventory()
        require("closed" in ledger.records and "deleted" in ledger.records
                and len(receipts) == 2 and receipts[0][0] != receipts[1][0]
                and all(time.time() < upper <= ledger.window.end for _, upper in receipts))
        nonce = secrets.token_hex(32)
        require(self.remote.denied(pin, parent, receipts[0][0], receipts[1][0], nonce) is True)
        return all(time.time() < upper for _, upper in receipts)
