"""Disabled host-side delivery. No CLI, ambient credentials or object menu.

The trusted operator owns an exclusive staging writer and a durable reservation
per digest. Never release on missing proof, process death or transport loss.
Only the private encrypted-plan callback may receive the short-lived ticket.
"""
from datetime import datetime
import hashlib
from http.client import HTTPSConnection
import logging
from pathlib import Path
import re
import runpy
import secrets
import time
from urllib.parse import parse_qs, urlsplit

HERE = Path(__file__).resolve().parent
HOST = "fdc03af65091401927c0557d895df743.r2.cloudflarestorage.com"
PREFIX = "/arcforge-platform-tfstate-writer-restore/boot/"
LIMIT = 1048576
OWNER = "x-amz-meta-writer-attempt"


def require(ok):
    if not ok:
        raise RuntimeError("Staging refused")


def _request(method, path, headers, body):
    conn = HTTPSConnection(HOST, timeout=15)
    try:
        conn.request(method, path, body, headers)
        response = conn.getresponse()
        raw = response.read(LIMIT + 1)
        require(len(raw) <= LIMIT)
        return response.status, response.getheader(OWNER), response.getheader("ETag"), raw
    finally:
        conn.close()


class _Object:
    def __init__(self, expected, key_id, secret):
        from botocore.credentials import Credentials
        require(re.fullmatch("[a-f0-9]{64}", expected) and re.fullmatch("[a-f0-9]{32}", key_id)
                and re.fullmatch("[a-f0-9]{64}", secret))
        self.path = PREFIX + expected + ".json"
        self.credentials = Credentials(key_id, secret)

    def _sign(self, method, headers, body, ticket=False):
        from botocore.auth import S3SigV4Auth, S3SigV4QueryAuth
        from botocore.awsrequest import AWSRequest
        require(not logging.getLogger("botocore.auth").isEnabledFor(logging.DEBUG)
                and not HTTPSConnection.debuglevel)
        req = AWSRequest(method=method, url="https://" + HOST + self.path,
                         data=body, headers=headers)
        signer = (S3SigV4QueryAuth(self.credentials, "s3", "auto", expires=900) if ticket
                  else S3SigV4Auth(self.credentials, "s3", "auto"))
        signer.add_auth(req)
        return req

    def send(self, method, headers=None, body=None):
        req = self._sign(method, headers or {}, body)
        return _request(method, self.path, dict(req.headers), body)

    def ticket(self):
        signed = self._sign("GET", {}, None, ticket=True)
        query = parse_qs(urlsplit(signed.url).query, strict_parsing=True, keep_blank_values=True)
        issued = datetime.strptime(query["X-Amz-Date"][0], "%Y%m%dT%H%M%SZ")
        key = self.credentials.access_key
        signature, = query["X-Amz-Signature"]
        require(re.fullmatch("[a-f0-9]{64}", signature) and query == {
            "X-Amz-Algorithm": ["AWS4-HMAC-SHA256"],
            "X-Amz-Credential": [f"{key}/{issued:%Y%m%d}/auto/s3/aws4_request"],
            "X-Amz-Date": [issued.strftime("%Y%m%dT%H%M%SZ")], "X-Amz-Expires": ["900"],
            "X-Amz-SignedHeaders": ["host"], "X-Amz-Signature": [signature],
        })
        return dict(key_id=key, issued=issued.strftime("%Y-%m-%dT%H:%M:%SZ"), signature=signature)


def _owned(obj, nonce, body):
    status, owner, etag, actual = obj.send("GET")
    require(status == 200 and owner == nonce and actual == body
            and re.fullmatch('"[a-fA-F0-9]{32}"', etag))
    return etag


def _clear(obj, nonce, body, owner, url):
    # Never assume a lost PUT did not commit. Only our exact nonce and bytes
    # under a continuously exclusive writer permit conditional deletion.
    try:
        etag = _owned(obj, nonce, body)
        require(owner.current(nonce) is True)
        status = obj.send("DELETE", {"If-Match": etag})[0]
    finally:
        try:
            absent = obj.send("GET")[0] == 404
        finally:
            denied = url is None or _request("GET", url, {}, None)[0] in (403, 404)
        require(absent and denied)
    require(status == 204 and owner.current(nonce) is True)


def stage(expected, key_id, secret, owner, consume, *, nonce=None):
    """No retries. consume must return True only after verified first boot.

    owner.reserve(digest, nonce) commits once before PUT, current(nonce)
    proves uninterrupted sole writer control, cleared(nonce) records absence
    without releasing the reservation. Independently retire access afterward.
    """
    try:
        body = runpy.run_path(str(HERE / "prepare-bundle.py"))["payload"]()
        require(0 < len(body) <= LIMIT and hashlib.sha256(body).hexdigest() == expected)
        obj = _Object(expected, key_id, secret)
        nonce = secrets.token_hex(32) if nonce is None else nonce
        require(type(nonce) is str and re.fullmatch("[a-f0-9]{64}", nonce))
        require(owner.reserve(expected, nonce) is True and owner.current(nonce) is True)
        url = None
        try:
            require(obj.send("PUT", {"If-None-Match": "*", OWNER: nonce}, body)[0] == 200)
            _owned(obj, nonce, body)
            require(owner.current(nonce) is True)
            ticket = obj.ticket()
            installer = runpy.run_path(str(HERE / "install-recovery.py"))
            # Reconstruct the exact same request as first boot, without
            # exporting a URL, shell argument, request trace or bearer.
            url = installer["delivery_path"](ticket, expected, time.time())
            require(installer["download"](ticket, expected, time.time()) == body)
            require(owner.current(nonce) is True and consume(dict(ticket, digest=expected)) is True)
        finally:
            _clear(obj, nonce, body, owner, url)
            require(owner.cleared(nonce) is True)
        return True
    except Exception:
        pass
    raise RuntimeError("Delivery incomplete. Reconcile object, ticket and host. Never retry.")
