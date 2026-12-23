"""Private prepaid request handler. No public routes or automatic fallback.

One writer per ledger. The accepted TLS socket belongs to the dedicated
service binding bridge. Its client certificate is pinned independently of
the request. Never log request bodies, prompts, headers or tickets.
"""
from hashlib import sha256
import hmac
import json
import re
import ssl

import key_day
from openai_provisioning import ACCOUNT, require
from prepaid_wallet import Insufficient
from router_runtime import OWNER, canonical, identifier

IDENTITY = {"account", "policy", "generation", "credentialId"}
ADMIT = IDENTITY | {"requestId", "resource", "model", "catalog", "input", "outputLimit"}
OBSERVED = set(OWNER) | set(("keyRef version supplier revision policy resource at requestId "
                            "reservationId model ceilingMicros generationId input output cached").split())


def unique(pairs):
    data = dict(pairs)
    require(len(data) == len(pairs))
    return data


class Bridge:
    def __init__(self, tickets, authority, peer_sha256):
        require(re.fullmatch("[0-9a-f]{64}", peer_sha256))
        self.peer = peer_sha256
        self.t = tickets
        self.a = authority
        self.w = tickets.wallet
        self.w.db.execute("""CREATE TABLE IF NOT EXISTS bridge_nonces(
            nonce TEXT PRIMARY KEY, until_ms INTEGER NOT NULL) STRICT""")
        self.w.db.execute("CREATE INDEX IF NOT EXISTS bridge_expiry ON bridge_nonces(until_ms)")
        self.w.db.execute("""CREATE TABLE IF NOT EXISTS bridge_observations(
            reservation TEXT PRIMARY KEY, provider_request TEXT UNIQUE NOT NULL,
            digest TEXT NOT NULL) STRICT""")

    def post(self, sock, path, body):
        """Return HTTP status and compact JSON bytes. No exception details."""
        try:
            require(isinstance(sock, ssl.SSLSocket) and sock.server_side
                    and sock.context.verify_mode == ssl.CERT_REQUIRED)
            cert = sock.getpeercert(binary_form=True)
            require(cert and hmac.compare_digest(self.peer, sha256(cert).hexdigest()))
            require(type(body) is bytes and 0 < len(body) <= 1048576)
            doc = json.loads(body.decode("utf8"), object_pairs_hook=unique)
            require(type(doc) is dict and set(doc) == {"nonce", "at", "payload"})
            nonce, at, p = doc["nonce"], doc["at"], doc["payload"]
            require(re.fullmatch("[0-9a-f]{32}", nonce) and type(p) is dict)
            with self.w.runtime._write():
                now = self.w.readers.now_ms()
                require(type(now) is int and type(at) is int and now - 5000 <= at <= now + 1000)
                self.w.db.execute("DELETE FROM bridge_nonces WHERE until_ms < ?", (now,))
                self.w.db.execute("INSERT INTO bridge_nonces VALUES (?,?)", (nonce, at + 5000))
            result = self._handle(path, p, now)
            raw = canonical(dict(result, nonce=nonce)).encode("ascii")
            require(len(raw) <= 16384)
            return 200, raw
        except Exception:
            return 503, b'{}'

    def _handle(self, path, p, now):
        if path == "/v1/observe":
            return self._observe(p)
        require(path in ("/v1/classify", "/v1/admit"))
        require(set(p) == (IDENTITY if path == "/v1/classify" else ADMIT))
        require(ACCOUNT.fullmatch(p["account"]) and p["account"] != "c8g5zq")
        require(identifier(p["policy"]) and identifier(p["generation"]))
        require(p["credentialId"] is None or identifier(p["credentialId"]))
        # Resolve from current private inventory on both calls, never from
        # a prior classification. Unknown or retired bindings cannot route.
        mode = self.a.classify({k: p[k] for k in IDENTITY}, now)
        require(mode in ("legacy", "dedicated"))
        if path == "/v1/classify":
            return dict(mode=mode)
        require(mode == "dedicated" and identifier(p["credentialId"]))
        require(identifier(p["requestId"]) and identifier(p["resource"]))
        require(p["catalog"] == "openai/" + p["model"])
        require(type(p["input"]) is str and p["input"] and type(p["outputLimit"]) is int
                and p["outputLimit"] > 0)
        # The authority derives the installed revision and worst case cost
        # from trusted state. No user-supplied price or payer is accepted.
        job, revision, q = self.a.quote(dict(p), now)
        require(job["account"] == p["account"] and type(revision) is int and revision > 0)
        require(all(q[k] == p[k] for k in ("policy", "requestId", "model", "resource")))
        require(q["service"] == "ai" and q["reservedAt"] == now)
        if self.w.db.execute("SELECT 1 FROM holds WHERE request=?", (p["requestId"],)).fetchone():
            return dict(status="duplicate")
        args = job, revision, q, p["input"], p["outputLimit"]
        try:
            self.t.reserve(*args)
        except Insufficient:
            return dict(status="insufficient")
        ticket = self.t.claim(*args)
        return dict(status="claimed", ticket=dict(
            claim=ticket["claim"], priceId=ticket["priceId"], maximumE8=ticket["maximumE8"],
            sha256=ticket["sha256"], signature=ticket["signature"].hex()))

    def _observe(self, p):
        require(set(p) == {"status", "event", "sha256", "providerRequest"} and p["status"] == "observed")
        e = p["event"]
        require(type(e) is dict and set(e) == OBSERVED and identifier(e["reservationId"]))
        require(re.fullmatch("req_[A-Za-z0-9_-]{1,180}", p["providerRequest"]))
        rid = e["reservationId"]
        digest = sha256(canonical(p).encode()).hexdigest()
        envelope = self.a.authenticated_observation(json.loads(canonical(p)))
        verified = self.w.runtime.verify_usage(envelope)
        require(canonical({k: verified[k] for k in OBSERVED}) == canonical(e))
        with self.w.runtime._write():
            op = self.w.db.execute("SELECT digest FROM prepaid_operations WHERE reservation=? AND request=?",
                                   (rid, e["requestId"])).fetchone()
            require(op and op[0] == p["sha256"])
            self.w.db.execute("INSERT INTO bridge_observations VALUES(?,?,?) ON CONFLICT(reservation) DO NOTHING",
                              (rid, p["providerRequest"], digest))
            require(self.w.db.execute("SELECT digest FROM bridge_observations WHERE reservation=?",
                                      (rid,)).fetchone()[0] == digest)
        # An interrupted write may replay only the identical authenticated
        # observation. It cannot cause a second dispatch or final settlement.
        self.w.runtime.record_usage(envelope, expected_reservation=rid)
        try:
            key_day.update_pending(self.w, rid)
        except Exception:
            # Record the verified usage even if there is no smaller safe bound.
            # The existing hold remains until final supplier reconciliation.
            pass
        return dict(status="recorded")
