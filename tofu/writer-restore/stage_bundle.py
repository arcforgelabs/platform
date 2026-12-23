"""Disabled host-side delivery. No CLI, ambient credentials or object menu.

The trusted operator owns an exclusive staging writer and a durable reservation
per digest. Never release on missing proof, process death or transport loss.
Only the private encrypted-plan callback may receive the short-lived ticket.
"""
from datetime import datetime, timezone
from dataclasses import dataclass
import ssl
import hashlib
import json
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


def freeze(ticket):
    require(type(ticket) is dict and all(type(k) is type(v) is str for k, v in ticket.items()))
    return json.dumps(ticket, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _request(method, path, headers, body):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.load_verify_locations(cafile="/etc/ssl/certs/ca-certificates.crt")
    conn = HTTPSConnection(HOST, timeout=15, context=ctx)
    try:
        conn.request(method, path, body, headers)
        response = conn.getresponse()
        raw = response.read(LIMIT + 1)
        require(len(raw) <= LIMIT)
        return response.status, response.getheader(OWNER), response.getheader("ETag"), raw
    finally:
        conn.close()


@dataclass(frozen=True, repr=False)
class Session:
    path: str
    actions: tuple
    expires: int
    key_id: str
    secret: str
    token: str

    def fields(self):
        return self.key_id, self.secret, self.token

    def check(self, path, actions):
        require(self.path == path and self.actions == actions
                and type(self.expires) is int and time.time() < self.expires <= time.time() + 1200
                and re.fullmatch("[a-zA-Z0-9_-]{16,128}", self.key_id)
                and re.fullmatch("[a-zA-Z0-9._~+/=-]{16,256}", self.secret)
                and re.fullmatch("[a-zA-Z0-9._~+/=-]{16,2048}", self.token)
                and len(set(self.fields())) == 3)


WRITE = ("GetObject", "PutObject", "DeleteObject")
READ = ("GetObject",)


def check_pair(path, writer, reader):
    require(type(writer) is type(reader) is Session)
    writer.check(path, WRITE)
    reader.check(path, READ)
    require(len(set(writer.fields() + reader.fields())) == 6)


class _Object:
    def __init__(self, expected, writer, reader):
        from botocore.credentials import Credentials
        require(re.fullmatch("[a-f0-9]{64}", expected))
        self.path = PREFIX + expected + ".json"
        check_pair(self.path, writer, reader)
        self.writer, self.reader = writer, reader
        self.credentials = Credentials(writer.key_id, writer.secret, writer.token)
        self.download = Credentials(reader.key_id, reader.secret, reader.token)

    def _sign(self, method, headers, body, ticket=False):
        from botocore.auth import S3SigV4Auth, S3SigV4QueryAuth
        from botocore.awsrequest import AWSRequest
        require(not logging.getLogger("botocore.auth").isEnabledFor(logging.DEBUG)
                and not HTTPSConnection.debuglevel)
        if ticket:
            require(method == "GET")
            self.reader.check(self.path, READ)
        self.writer.check(self.path, WRITE)
        req = AWSRequest(method=method, url="https://" + HOST + self.path,
                         data=body, headers=headers)
        signer = (S3SigV4QueryAuth(self.download, "s3", "auto", expires=900) if ticket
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
        require(issued.replace(tzinfo=timezone.utc).timestamp() + 900 <= self.reader.expires)
        key = self.download.access_key
        signature, = query["X-Amz-Signature"]
        require(re.fullmatch("[a-f0-9]{64}", signature) and query == {
            "X-Amz-Algorithm": ["AWS4-HMAC-SHA256"],
            "X-Amz-Credential": [f"{key}/{issued:%Y%m%d}/auto/s3/aws4_request"],
            "X-Amz-Date": [issued.strftime("%Y%m%dT%H%M%SZ")], "X-Amz-Expires": ["900"],
            "X-Amz-Security-Token": [self.reader.token], "X-Amz-SignedHeaders": ["host"], "X-Amz-Signature": [signature],
        })
        return dict(key_id=key, session_token=self.reader.token, issued=issued.strftime("%Y-%m-%dT%H:%M:%SZ"), signature=signature)


def _owned(obj, nonce, body):
    status, owner, etag, actual = obj.send("GET")
    require(status == 200 and owner == nonce and actual == body
            and re.fullmatch('"[a-fA-F0-9]{32}"', etag))
    return etag


def _different(etag):
    require(type(etag) is str and re.fullmatch('"[a-fA-F0-9]{32}"', etag))
    return '"' + ("1" if etag[1] == "0" else "0") + etag[2:]


def _qualify(obj, nonce, body, owner):
    # Never issue a second PUT. Lost or ambiguous replies leave the key held.
    status, _, etag, _ = obj.send("PUT", {"If-None-Match": "*", OWNER: nonce}, body)
    require(status == 200 and owner.current(nonce) is True and _owned(obj, nonce, body) == etag)
    mismatch = _different(etag)
    require(owner.probe(nonce, etag, mismatch) is True and owner.current(nonce) is True)
    result = obj.send("DELETE", {"If-Match": mismatch})[0]
    require(result == 412 and owner.current(nonce) is True and _owned(obj, nonce, body) == etag)
    require(owner.qualified(nonce, etag) is True and owner.current(nonce) is True)
    return etag


def _clear(obj, nonce, body, owner, url, etag):
    # Only a proved 412, unchanged data and uninterrupted custody permit cleanup.
    try:
        require(owner.current(nonce) is True and _owned(obj, nonce, body) == etag)
        require(owner.deleting(nonce, etag) is True and owner.current(nonce) is True)
        status = obj.send("DELETE", {"If-Match": etag})[0]
    finally:
        try:
            absent = obj.send("GET")[0] == 404
        finally:
            denied = url is None or _request("GET", url, {}, None)[0] in (403, 404)
        require(absent and denied)
    require(status == 204 and owner.current(nonce) is True)


def stage(expected, writer, reader, owner, consume, *, nonce=None):
    """No retries. consume must return True only after verified first boot.

    owner.reserve(digest, nonce) commits once before PUT, current(nonce)
    proves uninterrupted sole writer control, cleared(nonce) records absence
    without releasing the reservation. Independently retire access afterward.
    """
    try:
        body = runpy.run_path(str(HERE / "prepare-bundle.py"))["payload"]()
        require(0 < len(body) <= LIMIT and hashlib.sha256(body).hexdigest() == expected)
        obj = _Object(expected, writer, reader)
        nonce = secrets.token_hex(32) if nonce is None else nonce
        require(type(nonce) is str and re.fullmatch("[a-f0-9]{64}", nonce))
        require(owner.reserve(expected, nonce) is True and owner.current(nonce) is True)
        etag = _qualify(obj, nonce, body, owner)
        url = None
        try:
            require(owner.current(nonce) is True)
            ticket = obj.ticket()
            original = freeze(ticket)
            installer = runpy.run_path(str(HERE / "install-recovery.py"))
            # Reconstruct the exact same request as first boot, without
            # exporting a URL, shell argument, request trace or bearer.
            url = installer["delivery_path"](ticket, expected, time.time())
            require(installer["download"](ticket, expected, time.time()) == body)
            require(owner.current(nonce) is True and freeze(ticket) == original
                    and consume(dict(ticket, digest=expected)) is True)
        finally:
            _clear(obj, nonce, body, owner, url, etag)
            require(owner.cleared(nonce) is True)
        return True
    except Exception:
        pass
    raise RuntimeError("Delivery incomplete. Reconcile object, ticket and host. Never retry.")
