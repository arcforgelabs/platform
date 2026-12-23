"""Gateway side of the private Router identity control. Never transmit keys."""
import json
import re
import secrets

from allowance_sync import _post
from router_runtime import canonical, require, validate, ACCOUNT, Held


def wire(kind, payload):
    return canonical(["arcforge-identity-v1", "production", kind, payload]).encode("ascii")


def digest(value):
    require(type(value) is str and re.fullmatch("[0-9a-f]{64}", value))
    return value


class IdentityClient:
    def __init__(self, authority):
        self.a = authority

    def _now(self):
        now = self.a.now_ms()
        require(type(now) is int and now > 0 and self.a.authoritative_time(now) is True)
        return now

    def _call(self, account, op, nonce, **fields):
        try:
            require(ACCOUNT.fullmatch(account) and account != "c8g5zq")
            now = self._now()
            cmd = dict(account=account, op=op, nonce=digest(nonce), at=now, expires=now+30000, **fields)
            require(self.a.authorize_identity(json.loads(canonical(cmd))) is True)
            sig = self.a.sign_identity(wire("command", cmd))
            require(type(sig) is bytes and len(sig) == 64)
            outer = secrets.token_hex(16)
            payload = dict(command=cmd, signature=sig.hex())
            data = canonical(dict(account=account, nonce=outer, payload=payload)).encode("ascii")
            require(len(data) <= 16384 and now <= self._now() < cmd["expires"])
            result = _post(self.a.router_control_credentials(account), "identity", data)
            require(set(result) == {"nonce", "account", "result"} and result["nonce"] == outer
                    and result["account"] == account)
            proof = result["result"]
            receipt = self.verify(proof, nonce)
            require(receipt["op"] == op and receipt["account"] == account
                    and now <= receipt["at"] <= self._now() < cmd["expires"])
            return proof
        except Exception:
            pass
        raise Held("identity readback required")

    def verify(self, proof, nonce):
        require(set(proof) == {"receipt", "signature"})
        body, sig = proof["receipt"], proof["signature"]
        require(type(sig) is str and re.fullmatch("[0-9a-f]{128}", sig))
        require(self.a.verify_router_signature(wire("receipt", body), bytes.fromhex(sig)) is True)
        require(body["nonce"] == digest(nonce) and body["provider"] == "openai"
                and type(body["at"]) is int and 0 <= self._now() - body["at"] < 30000)
        if body.get("frozen") is False:
            require(type(body["leaseExpires"]) is int and self._now() < body["leaseExpires"])
        require(self.a.identity_evidence_verified(json.loads(canonical(body))) is True)
        return body

    def read(self, account, nonce):
        return self._call(account, "read", nonce)

    def freeze_and_drain(self, account, epoch):
        prior, revision, legacy = self.a.verified_predecessor(account)
        require(type(revision) is int and 0 <= revision < 2**53)
        if prior is None:
            digest(legacy)
        else:
            require(digest(prior) != epoch and legacy is None)
        self._call(account, "freeze", secrets.token_hex(32), expectedRevision=revision,
                   previousFreezeId=prior, freezeId=digest(epoch), legacyEvidence=legacy)

    def replace(self, job, value, *, expected_revision, freeze_id):
        validate(job)
        require(type(expected_revision) is int and 0 <= expected_revision < 2**53-1)
        evidence = self.a.verify_stored_version(dict(job), value)
        self._call(job["account"], "replace", secrets.token_hex(32), binding=dict(job),
                   expectedRevision=expected_revision, freezeId=digest(freeze_id),
                   custodyEvidence=digest(evidence), responsesOnly=True)

    def resume(self, job, revision, epoch, routes, expires):
        """Explicit operator path. Runtime.confirm_resume must read again afterward."""
        validate(job)
        require(type(revision) is int and 0 < revision < 2**53)
        require(type(expires) is int and expires > self._now())
        routes = json.loads(canonical(routes))
        require(type(routes) is list and routes)
        nonce = secrets.token_hex(32)
        require(self.a.resume_approved(dict(job), revision, digest(epoch),
                                       json.loads(canonical(routes)), expires) is True)
        proof = self._call(job["account"], "resume", nonce, expectedRevision=revision,
                           freezeId=epoch, routes=routes, leaseExpires=expires)
        r = proof["receipt"]
        require(r["frozen"] is False and r["exclusive"] is True and r["identityVerified"] is True
                and r["freezeId"] == epoch and type(r["revision"]) is int and r["revision"] == revision
                and canonical(r["routes"]) == canonical(routes) and r["leaseExpires"] == expires
                and canonical(r["binding"]) == canonical(job))
