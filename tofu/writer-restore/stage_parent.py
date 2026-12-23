"""Issuer-only proof for the one recovery file. No credential or URL export."""
from hashlib import sha256
import re
import secrets
from threading import Lock
from urllib.parse import urlsplit, parse_qs
import time
from xml.etree import ElementTree

import stage_bundle as delivery
from stage_custody import Window
from stage_ledger import require


def _quiet():
    require(not delivery.HTTPSConnection.debuglevel
            and not delivery.logging.getLogger("botocore.auth").isEnabledFor(delivery.logging.DEBUG))


def _prepare(path, parent, value, end):
    from botocore.auth import S3SigV4QueryAuth
    from datetime import datetime, timezone
    from botocore.awsrequest import AWSRequest
    from botocore.credentials import Credentials
    _quiet()
    request = AWSRequest(method="GET", url="https://" + delivery.HOST + path,
                         headers={"x-writer-probe": secrets.token_hex(32), "Cache-Control": "no-store"})
    credentials = Credentials(parent, sha256(value.encode("ascii")).hexdigest())
    lifetime = end - int(time.time()) - 2
    require(0 < lifetime <= 1200)
    S3SigV4QueryAuth(credentials, "s3", "auto", expires=lifetime).add_auth(request)
    parsed = urlsplit(request.url)
    query = parse_qs(parsed.query, strict_parsing=True)
    issued = datetime.strptime(query["X-Amz-Date"][0], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
    expiry = int(issued.timestamp()) + lifetime
    require(parsed.scheme == "https" and parsed.netloc == delivery.HOST and parsed.path == path
            and not parsed.fragment and expiry <= end and query["X-Amz-Expires"] == [str(lifetime)]
            and "x-writer-probe" in query["X-Amz-SignedHeaders"][0].split(";"))
    return parsed.query, dict(request.headers), expiry


class ParentProbe:
    """Two private header-bound requests, consumed even on lost replies."""

    def __init__(self, window, attempt, parent, value):
        require(type(window) is Window and type(parent) is str and type(value) is str
                and re.fullmatch("[a-f0-9]{32}", parent) and value != parent
                and re.fullmatch("[A-Za-z0-9_-]{32,200}", value))
        self._pin = window.check(attempt)
        self._window, self._attempt = window, attempt
        self._lock = Lock()
        self._start = time.time()
        self._mono = time.monotonic()
        self._first = _prepare(attempt.path, parent, value, window.end)
        self._last = _prepare(attempt.path, parent, value, window.end)
        require(self._first[0] != self._last[0])
        self._ready = False

    def __reduce__(self):
        raise TypeError("Private issuer probe")

    def _fresh(self, expiry):
        _quiet()
        wall, elapsed = time.time() - self._start, time.monotonic() - self._mono
        require(self._window.check(self._attempt) == self._pin and 0 <= wall < 1200
                and 0 <= elapsed < 1200 and abs(wall - elapsed) < 2 and time.time() < expiry)

    def _read(self, prepared, status, code):
        query, headers, expiry = prepared
        self._fresh(expiry)
        result, _, _, body = delivery._request("GET", self._attempt.path+"?"+query, headers, None)
        self._fresh(expiry)
        require(result == status and len(body) <= 8192 and b"<!" not in body)
        root = ElementTree.fromstring(body.decode("utf-8"))
        codes = root.findall("Code")
        require(root.tag == "Error" and len(codes) == 1 and not len(codes[0]) and codes[0].text == code)

    def before(self):
        with self._lock:
            first, self._first = self._first, None
            self._ready = False
            try:
                require(first is not None and self._last is not None)
                self._read(first, 404, "NoSuchKey")
                self._ready = True
                return True
            except BaseException:
                self._last = None
                return False

    def denied(self):
        with self._lock:
            last, self._last = self._last, None
            try:
                require(last is not None and self._ready and self._first is None)
                self._read(last, 403, "InvalidAccessKeyId")
                return True
            except BaseException:
                return False
            finally:
                self._ready = False
