"""One pre-bound worker stream. No listener, remote command runner or resume.

Trusted local code binds a single independently observed device, Google subject,
execution UID and approved order before receiving the first request. It chooses
the next permitted action and exact argument digest from its own state. Never
select a handler from the wire. Input and result values stay out of the journal.
An interruption at any point leaves the reservation held for reconciliation.
"""
from base64 import b64encode
from functools import wraps
import json
import re
from threading import RLock
import time

from cloud_jobs import requests
import cloud_peer
from cloud_transport import EXTRA, HEX, retirement
from dispatch_fence import private
from install_service import require, record
from supervised_install import canonical, digest


def serialized(fn):
    @wraps(fn)
    def locked(self, *args, **kwargs):
        with self.lock:
            return fn(self, *args, **kwargs)
    return locked


class Stream:
    def __init__(self, directory, order, device, subject, uid, pins, dispatch_key, observer_key, services):
        private(directory)
        lane = order["lane"]
        identity = requests(pins)[lane][1]["template"]["template"]["serviceAccount"]
        require(identity == order["identity"] and re.fullmatch("[a-zA-Z0-9]{10,32}", device)
                and re.fullmatch("writer-" + lane + "-[a-z0-9]{1,32}", order["execution"])
                and all(HEX.fullmatch(order[field]) for field in ("network", "receipt", "payload", "delegation"))
                and type(dispatch_key) is type(observer_key) is bytes and len(dispatch_key) == len(observer_key) == 32
                and dispatch_key != observer_key and services.current(digest(order)) is True)
        self.peer = dict(lane=lane, identity=identity, network=order["network"],
                         execution=order["execution"], device=device)
        self.uid, self.subject, self.pins = uid, subject, dict(pins)
        self.pin = digest(order)
        self.services = services
        self.dispatch_key, self.observer_key = dispatch_key, observer_key
        self.root = directory
        self.lock = RLock()
        self.prefix = lane + "-" + order["receipt"] + "-"
        self.seq, self.phase = 0, "challenge"
        record(directory, self.prefix + "bound", dict(peer=self.peer, uid=uid, subject=subject,
               order=self.pin, pins=digest(pins), observer=digest(observer_key.hex()),
               dispatcher=digest(dispatch_key.hex())))

    def _current(self):
        require(self.services.current(self.pin) is True)

    def _verify(self, sock, token):
        self._current()
        expiry = cloud_peer.google(token, self.subject, self.peer["identity"])
        cloud_peer.execution(self.peer, self.uid, self.pins, self.services.read_token)
        cloud_peer.device(sock, self.peer)
        require(time.time() < expiry)
        self._current()

    def _advance(self, phase, action):
        lane = self.peer["lane"]
        if action == "get":
            require(phase in ("loaded", "current", "starting", "joined", "reserved"))
            return phase
        if action == "current":
            require(phase in ("loaded", "current", "starting", "joined", "reserved"))
            return "current" if phase == "loaded" else phase
        if action in EXTRA[lane]:
            require(phase == "reserved")
            return phase
        wanted, next_phase = {"challenge": ("challenge", "input"), "input": ("input", "loaded"),
                              "current": ("record", "starting"), "starting": ("record", "joined"),
                              "joined": ("reserve", "reserved"), "reserved": ("record", "consumed"),
                              "consumed": ("pending", "pending")}[phase]
        require(action == wanted)
        return next_phase

    @serialized
    def receive(self, sock, token, path, raw, *, action, expected=None, local=None):
        """Local arguments are never taken from the request. local() takes no remote data.

        Use one authenticated POST per call. Pass only a single Authorization value.
        Reject duplicate headers, query parameters, redirects and proxy forwarding
        at the HTTP boundary. Failure makes the stream permanently unusable.
        """
        phase, self.phase = self.phase, "held"
        try:
            require(phase not in ("held", "pending", "retired"))
            require(path == "/v1/pilot/" + action and type(raw) is bytes and 0 < len(raw) <= 1048576)
            target = self._advance(phase, action)
            body = json.loads(raw)
            require(canonical(body) == raw)
            if phase == "challenge":
                nonce = body["nonce"]
                require(HEX.fullmatch(nonce) and raw == canonical(dict(self.peer, nonce=nonce))
                        and local is None and expected is None)
            else:
                require(raw == canonical(dict(peer=self.peer, sequence=self.seq, order=self.pin, data=expected)))
                if action == "current":
                    require(expected == self.pin)
                if action == "input":
                    require(expected is None)
                if action == "pending":
                    require(HEX.fullmatch(expected) and local is None)
            self._verify(sock, token)
            key = self.prefix + str(self.seq)
            request = digest([action, body])
            record(self.root, key + "-intent", dict(request=request, action=action, phase=phase))
            self._current()
            if phase == "challenge":
                statement = dict(self.peer, nonce=nonce, order=self.pin)
                signature = self.services.sign(b"writer-2059/cloud-bootstrap\0" + canonical(statement))
                reply = dict(statement=statement, signature=b64encode(signature).decode())
            else:
                result = True if action == "pending" else local()
                if action not in ("input", "get"):
                    require(result is True)
                if action == "checkpoint":
                    statement = canonical(dict(request=request, order=self.pin))
                    result = b64encode(self.services.sign(b"writer-2059/cloud-cleanup\0" + statement)).decode()
                reply = dict(request=request, result=result)
            self._current()
            encoded = canonical(reply)
            require(len(encoded) <= 1048576)
            if action == "pending":
                self.pending = dict(peer=dict(self.peer), uid=self.uid, request=request,
                                    order=self.pin, result=expected)
                record(self.root, self.prefix + "pending", self.pending)
            record(self.root, key + "-done", dict(reply=digest(reply)))
            self.seq += 1
            self.phase = target
            return encoded
        except Exception:
            pass
        raise RuntimeError("Task stream held for reconciliation.")

    @serialized
    def finalize(self):
        """Dispatcher only, after close. This cannot release the supervisor fence."""
        phase, self.phase = self.phase, "held"
        require(phase == "pending")
        self._current()
        pending = self.pending
        path = self.root / (self.prefix + "pending")
        require(canonical(json.loads(path.read_bytes())) == canonical(pending))
        cloud_peer.execution(self.peer, self.uid, self.pins, self.services.read_token, ended=True)
        proof = retirement(self.observer_key, self.dispatch_key, pending, self.services.observe)
        self._current()
        require(canonical(json.loads(path.read_bytes())) == canonical(pending))
        record(self.root, self.prefix + "retired", dict(pending=digest(pending), proof=proof))
        self.phase = "retired"
        return pending["result"]
