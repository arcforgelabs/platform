"""Private transport only. No invoker, listener, local authority or live pins.

The dispatcher verifies the Google signature, issuer, audience, subject and
expiry, matches the Cloud Run execution to its own durable reservation and
maps the peer to the exact enrolled device. A bearer alone cannot authorize
an order. It signs the existing order, never data supplied by the client.
"""
from base64 import b64decode
from contextlib import contextmanager
from hashlib import sha256
from http.client import HTTPSConnection
import json
import os
import re
import secrets
import ssl
import time
from urllib.parse import quote

import cloud_network
import cloud_signer
from install_service import require
from job_delegation import SERVICES
from restore_service import authenticated
from supervised_install import canonical, digest

HOST = "prod-writer-restore.tail652898.ts.net"
PORT = 9443
AUDIENCE = f"https://{HOST}:{PORT}/v1/pilot"
TOKEN_PATH = "instance/service-accounts/default/identity?audience=" + quote(AUDIENCE, safe="")
HEX = re.compile("[0-9a-f]{64}")
EXTRA = {"requester": {"authorize", "retain"}, "verifier": {"confirm"},
         "publisher": {"confirm"}, "cleanup": {"ready", "evidence"}, "inspector": set()}


def _post(cert, action, body):
    # System CA and fixed DNS verification plus a reviewed leaf certificate.
    # Disable implicit reconnect after checking the peer to prevent unpinned sends.
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    conn = HTTPSConnection("127.0.0.1", 1055, timeout=4, context=context)
    conn.auto_open = 0
    try:
        conn.set_tunnel(HOST, PORT)
        conn.connect()
        require(sha256(conn.sock.getpeercert(binary_form=True)).hexdigest() == cert)
        token = cloud_signer._metadata(TOKEN_PATH)
        require(re.fullmatch(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", token))
        raw = canonical(body)
        require(len(raw) <= 1048576)
        conn.request("POST", "/v1/pilot/" + action, raw,
                     {"Host": f"{HOST}:{PORT}", "Content-Type": "application/json",
                      "Authorization": "Bearer " + token})
        response = conn.getresponse()
        require(response.status == 200)
        limit = 32768 if action == "challenge" else 1048576
        raw = response.read(limit + 1)
        require(0 < len(raw) <= limit)
        data = json.loads(raw)
        require(type(data) is dict and canonical(data) == raw)
        return data
    finally:
        conn.close()


def _challenge(cert, key, peer):
    nonce = secrets.token_hex(32)
    start = time.monotonic()
    reply = _post(cert, "challenge", dict(peer, nonce=nonce))
    require(set(reply) == {"statement", "signature"})
    signed = (canonical(reply["statement"]), b64decode(reply["signature"], validate=True))
    row = authenticated(key, b"cloud-bootstrap", signed)
    order = row.pop("order")
    require(canonical(row) == canonical(dict(peer, nonce=nonce)) and HEX.fullmatch(order)
            and 0 <= time.monotonic() - start < 10)
    return order


class _Channel:
    def __init__(self, cert, peer, order):
        self.cert, self.peer, self.order = cert, peer, order
        self.phase = "input"
        self.sequence = 0

    def call(self, action, data):
        # No retries. Even a malformed acknowledgement leaves this object closed.
        phase, self.phase = self.phase, "closed"
        lane = self.peer["lane"]
        require(os.environ["CLOUD_RUN_EXECUTION"] == self.peer["execution"])
        if phase == "input":
            require(action == "input" and data is None)
        else:
            require(phase == "active" and action in ({"current", "get", "reserve", "record",
                                                      "pending"} | EXTRA[lane]))
        self.sequence += 1
        request = dict(peer=self.peer, order=self.order, sequence=self.sequence, data=data)
        reply = _post(self.cert, action, request)
        require(set(reply) == {"request", "result"} and reply["request"] == digest([action, request]))
        if action == "pending":
            require(reply["result"] is True)
            self.phase = "pending"
        elif action == "input":
            self.phase = "unbound"
        else:
            self.phase = "active"
        return reply["result"]

    def bind(self, local_order):
        # Caller independently rebuilds cloud_entry._order from the typed inputs.
        phase, self.phase = self.phase, "closed"
        require(phase == "unbound" and digest(local_order) == self.order)
        self.receipt = local_order["receipt"]
        self.phase = "active"


@contextmanager
def connected(lane, network, cert, key):
    """Image pins only. The caller must not suppress failure or retry.

    Network bootstrap is the only pre-challenge action. Send pending only
    after local consumption. The independent dispatcher owns retirement.
    """
    try:
        require(lane in SERVICES and HEX.fullmatch(network) and HEX.fullmatch(cert)
                and type(key) is bytes and len(key) == 32)
        identity = cloud_signer._identity(lane)
        execution = os.environ["CLOUD_RUN_EXECUTION"]
        with cloud_network.connected(lane, network) as device:
            require(os.environ["CLOUD_RUN_EXECUTION"] == execution)
            peer = dict(lane=lane, identity=identity, execution=execution, network=network, device=device)
            order = _challenge(cert, key, peer)
            require(os.environ["CLOUD_RUN_EXECUTION"] == execution)
            channel = _Channel(cert, peer, order)
            try:
                yield channel
                require(channel.phase == "pending")
            finally:
                channel.phase = "closed"
        return
    except Exception:
        pass
    raise RuntimeError("Private task incomplete. Reconcile the execution and device.")


def retirement(observer_key, dispatch_key, pending, observe):
    """Dispatcher only. pending is its own durable, single-attempt record.

    Observe after the connection closes. The observer checks Google and the
    tailnet independently. Only the dispatcher can CAS the same unresolved row.
    """
    require(type(dispatch_key) is bytes and len(dispatch_key) == 32)
    require(type(observer_key) is bytes and len(observer_key) == 32 and observer_key != dispatch_key)
    challenge = dict(nonce=secrets.token_hex(32), pending=digest(pending))
    expected = dict(challenge, peer=pending["peer"], order=pending["order"], exit_code=0,
                    task_count=1, attempts=1, execution_ended=True, device_absent=True)
    start = time.monotonic()
    reply = authenticated(observer_key, b"cloud-retired", observe(dict(challenge)))
    require(canonical(reply) == canonical(expected) and digest(pending) == challenge["pending"]
            and 0 <= time.monotonic() - start < 10)
    return digest(reply)
