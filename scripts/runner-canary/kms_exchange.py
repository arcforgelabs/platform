"""Exchange one approved job at a fixed Google KMS signer. No private key files.

The service supplies its own authenticated dispatch reader, durable reservation,
watchdog check, installation and assigned lane. No caller-supplied payload is signed.
"""
from base64 import b64encode, b64decode, urlsafe_b64encode
from hashlib import sha256
from http.client import HTTPSConnection
import json
import re
import time

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

import job_delegation as jobs
from install_service import NODES, require
from pilot_owner import active
from supervised_install import canonical, digest

PROJECT = "arcforge-runner-2059"
RING = f"projects/{PROJECT}/locations/australia-southeast1/keyRings/writer-2059"


def api(node, method, path, token, body=None):
    """Only cloud signer health and login use this local Tailscale CONNECT listener.

    HTTPSConnection performs TLS to the fixed OpenBao name after CONNECT.
    No proxy environment, host overrides, redirects, direct retry or admin token.
    """
    require(type(node) is int and node in NODES and token is None)
    require((method == "GET" and path == "sys/health" and body is None)
            or (method == "POST" and path in {jobs.mount(x) + "/login" for x in jobs.SERVICES}
                and type(body) is dict and set(body) == {"role", "jwt"} and body["role"] == "job"
                and type(body["jwt"]) is str and body["jwt"]))
    conn = HTTPSConnection("127.0.0.1", 1055, timeout=4)
    try:
        conn.set_tunnel(NODES[node], 8200)
        conn.request(method, "/v1/" + path, canonical(body) if body is not None else None,
                     {"Host": NODES[node] + ":8200", "Content-Type": "application/json"})
        response = conn.getresponse()
        require(response.status == 200)
        raw = response.read(65537)
        require(len(raw) <= 65536)
        return response.status, json.loads(raw)
    finally:
        conn.close()


def encoded(value):
    return urlsafe_b64encode(canonical(value)).rstrip(b"=")


def assertion(lane, claims, public, access):
    require(lane in jobs.SERVICES and isinstance(access, str)
            and re.fullmatch(r"[A-Za-z0-9._~+/=-]{1,8192}", access))
    version = f"{RING}/cryptoKeys/{lane}/cryptoKeyVersions/1"
    key = serialization.load_pem_public_key(public.encode("ascii"))
    require(isinstance(key, rsa.RSAPublicKey) and key.key_size == 3072)
    content = encoded({"alg": "RS256", "typ": "JWT"}) + b"." + encoded(claims)
    body = canonical({"digest": {"sha256": b64encode(sha256(content).digest()).decode("ascii")}})
    conn = HTTPSConnection("cloudkms.googleapis.com", timeout=4)
    try:
        conn.request("POST", "/v1/" + version + ":asymmetricSign", body,
                     {"Authorization": "Bearer " + access, "Content-Type": "application/json"})
        reply = conn.getresponse()
        require(reply.status == 200)
        raw = reply.read(8193)
        require(len(raw) <= 8192)
        result = json.loads(raw)
        require(result["name"] == version and result["protectionLevel"] == "SOFTWARE")
        signature = b64decode(result["signature"], validate=True)
        key.verify(signature, content, padding.PKCS1v15(), hashes.SHA256())
        return (content + b"." + urlsafe_b64encode(signature).rstrip(b"=")).decode("ascii")
    finally:
        conn.close()


def exchange(lane, node, installed, dispatch, get, receipt, authenticate, reserve, access, consume):
    try:
        return _exchange(lane, node, installed, dispatch, get, receipt, authenticate, reserve, access, consume)
    except Exception:
        # Transport and helper exceptions can include private request data.
        pass
    raise RuntimeError("Signer exchange stopped. Reconcile before proceeding.")


def _exchange(lane, node, installed, dispatch, get, receipt, authenticate, reserve, access, consume):
    """Called inside a single trusted helper. Reserve atomically across replicas before signing.

    authenticate checks independent job approval and durable cleanup status including prior
    retirement. reserve returns True only for a new persistent deployment/lane/run record.
    consume executes this service's task in process and returns its receipt digest.
    """
    require(lane in jobs.SERVICES)
    window = receipt["window"]

    def validate():
        proposal = jobs.proposal_for(dispatch, get, installed)
        jobs.verify_window(dispatch, get, installed, window, proposal)
        expected = dict(run=proposal["run"], source=proposal["source"],
                        approval=digest([proposal, window, installed]), start=window["start"],
                        end=window["end"], cluster=window["cluster"], store=installed["store"],
                        proof=installed["proof"], window=window, operation=proposal["operation"])
        require(canonical(receipt) == canonical(expected))
        require(authenticate(lane, digest(expected)) is True)
        require(290 <= expected["end"] - expected["start"] <= 300
                and expected["start"] <= time.time() < expected["start"] + 45)
        return expected

    expected = validate()
    active(lambda method, path, body: api(node, method, path, None, body), expected["cluster"])
    require(reserve(lane, expected["run"], digest(expected)) is True)
    bearer = access(f"writer-{lane}@{PROJECT}.iam.gserviceaccount.com")
    require(validate() == expected)
    claims = jobs.claim(lane, expected, int(time.time()))
    signed = assertion(lane, claims, installed["keys"][lane], bearer)
    require(authenticate(lane, digest(expected)) is True and claims["nbf"] <= time.time() < claims["exp"])
    code, result = api(node, "POST", jobs.mount(lane) + "/login", None, {"role": "job", "jwt": signed})
    require(code == 200)
    token = jobs.session(lane, result)
    require(time.time() < claims["exp"])
    proof = digest([expected, installed["proof"]]) if lane == "inspector" else digest(expected)
    require(authenticate(lane, digest(expected)) is True and claims["nbf"] <= time.time() < claims["exp"])
    require(consume(token, expected) == proof)
    return proof
