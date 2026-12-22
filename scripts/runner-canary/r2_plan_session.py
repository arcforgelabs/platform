"""Isolated pilot plan GET issuer. No ambient credentials, listener or CLI.

The installed custodian loads an already Staff-approved order. Its independent
timer owns a unique, finite read-only parent before this process can mint.
On disconnect the timer must retire that parent even without an issuer reply.
No parent creation, state access or inferred retirement in this adapter.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from http.client import HTTPSConnection
import json
import logging
import os
from pathlib import Path
import re
import secrets
import ssl
import stat
import time
from urllib.parse import parse_qs, urlsplit

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from github_evidence import _deadline, _unique
from github_plan import R2_BUCKET, R2_HOST, SHA256, RUN_ID, check_pointer
from github_writer_dispatch import Dispatch
from install_service import record, require
from job_delegation import proposal_for, verify_window
from supervised_install import canonical, digest
from writer_release import PILOT


@dataclass(frozen=True)
class Installation:
    directory: Path
    cleanup_key: bytes
    observe: object
    parent: object
    load: object
    get: object


INSTALLATION = None
_DOMAIN = b"writer-2059/r2-plan/v1\0"


def _observe(config, phase, order):
    challenge = secrets.token_hex(32)
    started = time.monotonic()
    with _deadline():
        signature = config.observe(phase, digest(order), challenge)
    require(time.monotonic() - started < 5 and INSTALLATION is config)
    message = canonical(dict(phase=phase, order=digest(order), challenge=challenge))
    Ed25519PublicKey.from_public_bytes(config.cleanup_key).verify(signature, _DOMAIN + message)


def _mint(order, token):
    require(type(token) is str and re.fullmatch("[!-~]{1,1024}", token)
            and not HTTPSConnection.debuglevel)
    path = "/client/v4/accounts/" + R2_HOST.split(".")[0] + "/r2/temp-access-credentials"
    # Leave room for the HTTP deadline inside the absolute custody window.
    ttl = order["end"] - int(time.time()) - 12
    require(0 < ttl <= 300)
    body = dict(bucket=R2_BUCKET, objects=[order["object"]], permission="object-read-only",
                ttlSeconds=ttl, parentAccessKeyId=order["parent"])
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_verify_locations(cafile="/etc/ssl/certs/ca-certificates.crt")
    conn = HTTPSConnection("api.cloudflare.com", 443, timeout=5, context=context)
    with _deadline():
        try:
            conn.set_debuglevel(0)
            conn.request("POST", path, canonical(body), {"Authorization": "Bearer " + token,
                                                        "Content-Type": "application/json"})
            response = conn.getresponse()
            raw = response.read(65537)
            require(response.status == 200 and len(raw) <= 65536)
            data = json.loads(raw, object_pairs_hook=_unique)
            require(data["success"] is True and data["errors"] == [])
            access = data["result"]
            key, secret, session = (access[k] for k in ("accessKeyId", "secretAccessKey", "sessionToken"))
            require(all(type(x) is str and re.fullmatch("[!-~]{1,16384}", x)
                        for x in (key, secret, session)) and key != order["parent"])
            return key, secret, session
        finally:
            conn.close()


def _pointer(order, access):
    from botocore.auth import S3SigV4QueryAuth
    from botocore.awsrequest import AWSRequest
    from botocore.credentials import Credentials
    require(not logging.getLogger("botocore.auth").isEnabledFor(logging.DEBUG))
    key, secret, session = access
    url = "https://" + R2_HOST + "/" + R2_BUCKET + "/" + order["object"]
    req = AWSRequest(method="GET", url=url)
    seconds = order["end"] - int(time.time()) - 15
    require(0 < seconds <= 300)
    S3SigV4QueryAuth(Credentials(key, secret, session), "s3", "auto", expires=seconds).add_auth(req)
    pointer = dict(grant_id=PILOT, plan_sha256=order["plan"], expires_at=order["end"], download_url=req.url)
    query = parse_qs(urlsplit(check_pointer(pointer, PILOT, order["plan"])).query, strict_parsing=True)
    signed, = query["X-Amz-Date"]
    issued = datetime.strptime(signed, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
    require(query["X-Amz-Credential"] == [f"{key}/{issued:%Y%m%d}/auto/s3/aws4_request"]
            and query["X-Amz-Security-Token"] == [session] and query["X-Amz-SignedHeaders"] == ["host"])
    return pointer


def _config():
    config = INSTALLATION
    require(type(config) is Installation and type(config.cleanup_key) is bytes and len(config.cleanup_key) == 32)
    info = config.directory.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o700)
    return config


def _issue():
    config = _config()
    dispatch, installed, receipt, parent = config.load()
    require(type(dispatch) is Dispatch and dispatch.inputs.operation in ("create", "remove")
            and dispatch.inputs.grant == PILOT and dispatch.inputs.compute == "github"
            and re.fullmatch("[a-f0-9]{32}", parent) and RUN_ID.fullmatch(str(dispatch.run))
            and SHA256.fullmatch(dispatch.inputs.plan_sha256))
    run, plan = str(dispatch.run), dispatch.inputs.plan_sha256
    order = dict(run=run, operation=dispatch.inputs.operation, plan=plan, source=dispatch.source,
                 receipt=digest(receipt), parent=parent, end=receipt["end"], bucket=R2_BUCKET,
                 object=f"plans/{PILOT}/{plan}.tfplan", permission="object-read-only")

    def check():
        window = receipt["window"]
        proposal = proposal_for(dispatch, config.get, installed)
        verify_window(dispatch, config.get, installed, window, proposal)
        require(INSTALLATION is config and digest(receipt) == order["receipt"]
                and receipt["approval"] == digest([proposal, window, installed])
                and all(receipt[k] == order[k] for k in ("run", "operation", "source"))
                and receipt["start"] == window["start"] and receipt["end"] == window["end"]
                and 290 <= window["end"] - window["start"] <= 300
                and window["start"] <= time.time() < window["start"] + 45)

    check()
    record(config.directory, "r2-plan-" + run, order)
    record(config.directory, "r2-parent-" + parent, order)
    _observe(config, "staff-approved-parent-armed", order)
    with config.parent(parent) as token:
        check()
        access = _mint(order, token)
    proof = dict(order, session=digest(access[0]))
    record(config.directory, "r2-issued-" + run, proof)
    _observe(config, "session-qualified", proof)
    check()
    return _pointer(order, access)


def issue():
    try:
        return _issue()
    except Exception:
        pass
    raise RuntimeError("R2 plan issuance incomplete. Reconcile before proceeding.")


def retirement(run):
    """A lost POST reply also needs independent proof covering all child sessions."""
    try:
        config = _config()
        require(RUN_ID.fullmatch(run))
        path = config.directory / ("r2-plan-" + run)
        order = json.loads(path.read_bytes(), object_pairs_hook=_unique)
        require(order["run"] == run and time.time() >= order["end"] + 10)
        _observe(config, "parent-retired-all-sessions-denied", order)
        record(config.directory, "r2-retired-" + run, order)
        return digest(order)
    except Exception:
        pass
    raise RuntimeError("R2 plan retirement unconfirmed")
