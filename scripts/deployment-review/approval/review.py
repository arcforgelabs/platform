"""Deployment review. Input authority and keys are installed separately."""
from dataclasses import dataclass
import base64
import hashlib
import json
import os
import re
import secrets
import time
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

ORIGIN = os.environ["REVIEW_ORIGIN"]
if not re.fullmatch(r"https://deploy-review-[1-9][0-9]{5,18}\.australia-southeast1\.run\.app", ORIGIN):
    raise ValueError("Invalid installed origin")
ACS, ENTITY = ORIGIN + "/saml/acs", ORIGIN + "/saml/metadata"
GROUP = os.environ["REVIEW_GROUP"]
if not re.fullmatch(r"deployment-approvers@arcforge[.]au", GROUP):
    raise ValueError("Invalid deployment group")
TARGET = "console-production"
RECEIPT = b"arcforge/approval-receipt/v1\n"
STATUS = b"arcforge/approval-status/v1\n"


@dataclass(frozen=True)
class Identity:
    request: str
    assertion: str
    subject: str
    groups: tuple
    until: int


def require(ok):
    if not ok:
        raise ValueError("Approval unavailable")


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def digest(value):
    return hashlib.sha256(value).hexdigest()


def hex64(value):
    return type(value) is str and re.fullmatch("[0-9a-f]{64}", value) is not None


def positive(n):
    return type(n) is int and 0 < n < 2**63


def token(value):
    require(hex64(value))
    return digest(value.encode("ascii"))


def validate(order, now):
    require(set(order) == {"binding", "slot", "summary", "requester", "job"})
    j = order["job"]
    fields = set("target operation scope commit generation pause fence deadline plan engine state confirmation_run delivery issue attempt journal".split())
    if j["operation"] == "target2-switch-814-v1":
        fields.update(("phase", "show", "trial"))
        require(j["phase"] in ("connect", "disconnect", "retire", "reset")
                and j["issue"] == 814 and hex64(j["trial"]) and hex64(j["show"])
                and j["journal"] == "t2-" + j["phase"] + "-" + str(j["generation"]))
        reservation = digest(encoded([TARGET, j["operation"], j["trial"], j["phase"]]))
        require(j["scope"] == digest(encoded([reservation, j["fence"], j["plan"], j["show"]])))
    else:
        require(j["operation"] == "console-artifacts-v1")
    require(set(j) == fields)
    d = j["delivery"]
    require(set(d) == set("run job workflow_sha challenge expires digest".split()))
    require(order["binding"] == digest(encoded(j)) and hex64(order["slot"]) and hex64(order["requester"]))
    require(j["target"] == TARGET
            and re.fullmatch("[a-zA-Z0-9_-]{1,96}", j["journal"])
            and re.fullmatch("[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}", j["pause"])
            and all(hex64(j[k]) for k in ("scope", "fence", "plan", "engine", "state"))
            and all(positive(j[k]) for k in ("generation", "issue", "attempt", "confirmation_run", "deadline"))
            and all(positive(d[k]) for k in ("run", "job", "expires"))
            and all(re.fullmatch("[a-f0-9]{40}", v) for v in (j["commit"], d["workflow_sha"]))
            and d["run"] != j["confirmation_run"] and hex64(d["challenge"])
            and now < d["expires"] <= min(now + 60, j["deadline"]) and j["deadline"] <= now + 1800)
    proof = dict(scope_sha256=j["scope"], workflow_sha=d["workflow_sha"], run_id=str(d["run"]),
                 challenge_sha256=d["challenge"], expires_at=str(d["expires"]))
    require(d["digest"] == digest(encoded(proof)))
    summary = order["summary"]
    require(type(summary) is str and summary.strip() and len(summary) <= 4000 and summary.isascii()
            and all(c.isprintable() or c == "\n" for c in summary))


class Owner:
    def __init__(self, transaction, member, subject, signer, public, verify, observer=None):
        self.tx, self.member, self.subject = transaction, member, subject
        self.sign, self.key, self.verify = signer, digest(public), verify
        require(hex64(subject) and len(public) == 32)
        require(observer != public)
        self.observer = observer

    def control(self, db, operation):
        row = db.get("control", TARGET)
        require(row and row["enabled"] is True and row["subject"] == self.subject
                and type(row["operations"]) is list and operation in row["operations"]
                and row["key"] == self.key and positive(row["generation"])
                and not db.get("denied", self.subject))
        return digest(encoded(row))

    def issue(self, order):
        validate(order, time.time())
        ref = order["binding"]
        job = order["job"]
        require(order["requester"] != self.subject and self.member() == self.subject)
        def save(db):
            now = int(time.time())
            validate(order, now)
            policy = self.control(db, job["operation"])
            nonce = secrets.token_hex(32)
            expires = job["delivery"]["expires"]
            db.create("targets", TARGET, dict(binding=ref))
            db.create("attempts", str(job["delivery"]["run"])+"-"+str(job["attempt"]), dict(binding=ref))
            db.create("journals", digest(job["journal"].encode()), dict(binding=ref))
            db.create("orders", ref, dict(order=order, issued=now, expires=expires, policy=policy,
                      nonce=nonce, challenge=digest(encoded([order, nonce, policy, now, expires]))))
            return dict(binding=ref, expires=expires)
        return self.tx(save)

    def current(self, db, ref):
        row = db.get("orders", ref)
        require(row and row["order"]["binding"] == ref
                and row["policy"] == self.control(db, row["order"]["job"]["operation"])
                and row["issued"] <= time.time() < row["expires"]
                and row["challenge"] == digest(encoded([row["order"], row["nonce"], row["policy"],
                                                       row["issued"], row["expires"]]))
                and db.get("targets", TARGET) == dict(binding=ref)
                and not db.get("spent", ref) and not db.get("cancelled", ref))
        validate(row["order"], time.time())
        return row

    def begin(self, ref, browser):
        require(hex64(ref))
        request = "_" + secrets.token_hex(32)
        def start(db):
            self.current(db, ref)
            db.create("browsers", token(browser), dict(binding=ref, request=request))
        self.tx(start)
        return request

    def callback(self, browser, response):
        session = self.tx(lambda db: db.get("browsers", token(browser)))
        require(session)
        ref = session["binding"]
        self.tx(lambda db: self.current(db, ref))
        identity = self.verify(response, session["request"], ACS, ENTITY)
        require(type(identity) is Identity and identity.request == session["request"]
                and identity.subject == self.subject == self.member()
                and identity.groups == (GROUP,) and hex64(identity.assertion))
        csrf = secrets.token_hex(32)
        def show(db):
            row = self.current(db, ref)
            require(time.time() < identity.until)
            db.create("assertions", identity.assertion, dict(binding=ref))
            db.create("presented", ref, dict(browser=token(browser), csrf=token(csrf),
                      assertion=identity.assertion, until=min(row["expires"], identity.until)))
            return dict(order=row["order"], expires=min(row["expires"], identity.until), csrf=csrf)
        return self.tx(show)

    def decide(self, browser, csrf, choice):
        require(choice in ("approve", "cancel"))
        if choice == "approve":
            require(self.member() == self.subject)
        def record(db):
            ref = db.get("browsers", token(browser))["binding"]
            row = self.current(db, ref)
            shown = db.get("presented", ref)
            require(shown and shown["csrf"] == token(csrf) and shown["browser"] == token(browser)
                    and time.time() < shown["until"])
            decision = dict(at=int(time.time()), choice=choice, subject=self.subject,
                            assertion=shown["assertion"], challenge=row["challenge"])
            db.create("decisions", ref, decision)
            if choice == "cancel":
                db.create("cancelled", ref, dict(at=decision["at"]))
                db.delete("targets", TARGET)
            return dict(choice=choice)
        return self.tx(record)

    def observe(self, payload, signature):
        require(self.observer is not None)
        raw = base64.b64decode(payload, validate=True)
        prefix = b"arcforge/approval-observation/v1\n"
        require(len(raw) <= 4096 and raw.startswith(prefix))
        Ed25519PublicKey.from_public_bytes(self.observer).verify(base64.b64decode(signature, validate=True), raw)
        evidence = json.loads(raw[len(prefix):])
        require(raw == prefix + encoded(evidence)
                and set(evidence) == {"binding", "receipt", "at", "outcome", "evidence"}
                and positive(evidence["at"]) and evidence["outcome"] in ("verified", "reconciled")
                and all(hex64(evidence[k]) for k in ("binding", "receipt", "evidence")))
        ref = evidence["binding"]
        def retire(db):
            spent = db.get("spent", ref)
            require(db.get("targets", TARGET) == dict(binding=ref)
                    and spent and spent["receipt"] == evidence["receipt"]
                    and spent["at"] <= evidence["at"] <= time.time())
            db.create("observed", ref, evidence)
            db.delete("targets", TARGET)
            return dict(outcome=evidence["outcome"])
        return self.tx(retire)

    def exchange(self, ref, query, spend):
        require(hex64(ref) and hex64(query))
        if spend:
            require(self.member() == self.subject)
        def action(db):
            if not spend:
                receipt = db.get("spent", ref)
                state = ("spent-unresolved" if receipt else "cancelled" if db.get("cancelled", ref)
                         else "unspent-held" if db.get("orders", ref) else "unknown")
                if receipt and (observation := db.get("observed", ref)):
                    require(observation["receipt"] == receipt["receipt"])
                    state = observation["outcome"]
                return STATUS + encoded(dict(binding=ref, query=query, state=state,
                                        receipt=receipt and receipt["receipt"], at=int(time.time()))), None
            row = self.current(db, ref)
            shown, decision = db.get("presented", ref), db.get("decisions", ref)
            require(decision and decision["choice"] == "approve" and decision["subject"] == self.subject
                    and decision["challenge"] == row["challenge"] and decision["assertion"] == shown["assertion"])
            job = row["order"]["job"]
            now = int(time.time())
            require(row["issued"] <= decision["at"] <= now < shown["until"])
            payload = RECEIPT + encoded(dict(job=job, query=query, issued=row["issued"], consumed=now,
                expires=shown["until"], challenge=row["challenge"], subject=self.subject, key_id=self.key,
                generation=job["generation"], authority=row["policy"], proof=digest(encoded(decision)),
                method="workspace-review-v1", issue=job["issue"]))
            require(len(payload) <= 16384)
            db.create("spent", ref, dict(receipt=digest(payload), at=now))
            return payload, shown["until"]
        payload, until = self.tx(action)
        signature = self.sign(payload)
        require(len(signature) == 64 and (until is None or time.time() < until))
        return dict(payload=base64.b64encode(payload).decode(), signature=base64.b64encode(signature).decode())
