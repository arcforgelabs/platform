"""No provider requests. Exercise browser, private IAM boundary and durable records."""
import copy
import os
import re
import secrets
import threading
import time
import unittest
import base64
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock, patch

os.environ["REVIEW_ORIGIN"] = "https://deploy-review-123456789.australia-southeast1.run.app"
os.environ["REVIEW_GROUP"] = "@".join(("deployment-approvers", "arcforge.au"))
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from approval import browser, http_owner
from approval.review import (GROUP, ORIGIN, Identity, Owner, TARGET, digest, encoded, require)


class DB:
    def __init__(self):
        self.data = {}
        self.lock = threading.Lock()

    def transaction(self, op):
        with self.lock:
            prior = copy.deepcopy(self.data)
            try:
                return op(self)
            except Exception:
                self.data = prior
                raise

    def get(self, name, key):
        return self.data.get((name, key))

    def create(self, name, key, val):
        require((name, key) not in self.data)
        self.data[name, key] = val

    def delete(self, name, key):
        del self.data[name, key]


class Flow(unittest.TestCase):
    def test_staged_service(self):
        from approval.app import build
        with patch.dict(os.environ, ACTIVATION="held", SERVICE_ROLE="owner", K_REVISION="fixture"):
            client = build().test_client()
            self.assertEqual(client.get("/ready").json["activation"], "held")
            self.assertEqual(client.post("/consume").status_code, 404)

    def test_observer(self):
        self.open()
        self.assertEqual(self.decide(), 200)
        self.assertEqual(self.exchange().status_code, 200)
        observer = Ed25519PrivateKey.generate()
        self.owner.observer = observer.public_key().public_bytes_raw()
        record = dict(binding=self.ref, receipt=self.db.get("spent", self.ref)["receipt"],
                      at=int(time.time()), evidence="4"*64, outcome="verified")
        raw = b"arcforge/approval-observation/v1\n" + encoded(record)
        body = dict(payload=base64.b64encode(raw).decode(), signature=base64.b64encode(b"0"*64).decode())
        self.assertEqual(self.call("observe", body).status_code, 409)
        self.assertIsNotNone(self.db.get("targets", TARGET))
        body["signature"] = base64.b64encode(observer.sign(raw)).decode()
        self.assertEqual(self.call("observe", body).status_code, 200)
        self.assertEqual(self.exchange().status_code, 409)
        self.assertIsNone(self.db.get("targets", TARGET))

    def setUp(self):
        d = dict(run=42, job=12, workflow_sha="a"*40, challenge="d"*64, expires=int(time.time())+55)
        job = dict(scope="1"*64, target=TARGET, operation="console-artifacts-v1", commit="c"*40,
                   pause="00000000-0000-0000-0000-000000000000", generation=1, fence="e"*64,
                   deadline=d["expires"], plan="b"*64, engine="a"*64, state="2"*64, confirmation_run=41,
                   issue=1234, attempt=1, journal="deploy-1", delivery=d)
        self.order = dict(job=job, slot="5"*64, requester="7"*64, summary="Deploy <exact> plan")
        self.bind()
        self.db = DB()
        key = Ed25519PrivateKey.generate()
        self.subject = "8"*64
        self.member = Mock(return_value=self.subject)
        self.sign = Mock(side_effect=key.sign)
        self.provider = Mock()
        self.provider.redirect.side_effect = lambda r: "https://example.invalid/" + r
        def verify(data, req, acs, entity):
            require(data == "fixture")
            return Identity(req, "9"*64, self.subject, (GROUP,), d["expires"])
        public = key.public_key().public_bytes_raw()
        self.db.create("control", TARGET, dict(enabled=True, generation=4, key=digest(public),
                       subject=self.subject, operations=["console-artifacts-v1"]))
        self.owner = Owner(self.db.transaction, self.member, self.subject, self.sign, public, verify)
        self.private = http_owner.create(self.owner, lambda h: h, "front", "controller")
        def post(route, data):
            reply = self.call(route, data, "front")
            require(reply.status_code == 200)
            return reply.json
        self.web = browser.create(post, self.provider).test_client()

    def bind(self):
        job = self.order["job"]
        d = job["delivery"]
        d["digest"] = digest(encoded(dict(scope_sha256=job["scope"], workflow_sha=d["workflow_sha"],
            run_id=str(d["run"]), challenge_sha256=d["challenge"], expires_at=str(d["expires"]))))
        self.ref = self.order["binding"] = digest(encoded(job))

    def call(self, path, data, who="controller"):
        return self.private.test_client().post("/"+path, json=data, headers={"Authorization": who})

    def exchange(self, route="consume", who="controller"):
        return self.call(route, dict(binding=self.ref, query=secrets.token_hex(32)), who)

    def open(self):
        self.assertEqual(self.call("orders", self.order).status_code, 201)
        self.assertEqual(self.web.get("/review/"+self.ref, base_url=ORIGIN).status_code, 302)
        page = self.web.post("/saml/acs", base_url=ORIGIN, data={"SAMLResponse": "fixture"})
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"&lt;exact&gt;", page.data)
        self.assertEqual(page.headers["Cache-Control"], "no-store")
        self.assertEqual(page.headers["Referrer-Policy"], "same-origin")
        self.csrf = re.search(b'name="csrf" value="([a-f0-9]{64})"', page.data)[1].decode()

    def decide(self, choice="approve", origin=ORIGIN):
        return self.web.post("/decision", base_url=ORIGIN, headers={"Origin": origin},
                             data=dict(csrf=self.csrf, choice=choice)).status_code

    def test_two_consumers(self):
        self.open()
        self.assertEqual(self.exchange().status_code, 409)
        self.assertEqual(self.decide(origin="https://example.invalid"), 409)
        self.assertEqual(self.decide(), 200)
        self.assertEqual(self.exchange(who="front").status_code, 409)
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda _: self.exchange().status_code, range(2)))
        self.assertEqual(sorted(results), [200, 409])
        self.assertEqual(self.sign.call_count, 1)

    def test_cancel(self):
        self.open()
        self.assertEqual(self.decide("cancel"), 200)
        self.assertEqual(self.exchange().status_code, 409)
        self.assertEqual(self.call("orders", self.order).status_code, 409)
        self.assertIsNone(self.db.get("targets", TARGET))

    def test_loss_after_commit(self):
        self.open()
        self.assertEqual(self.decide(), 200)
        self.sign.side_effect = TimeoutError
        self.assertEqual(self.exchange().status_code, 409)
        self.assertIsNotNone(self.db.get("spent", self.ref))
        self.assertEqual(self.exchange().status_code, 409)
        self.assertEqual(self.sign.call_count, 1)

    def test_deny(self):
        self.open()
        self.assertEqual(self.decide(), 200)
        self.db.create("denied", self.subject, dict(reason="fixture"))
        self.assertEqual(self.exchange().status_code, 409)
        self.assertIsNone(self.db.get("spent", self.ref))

    def test_binding_and_caller(self):
        self.assertEqual(self.call("orders", self.order, "front").status_code, 409)
        self.order["job"]["attempt"] += 1
        self.assertEqual(self.call("orders", self.order).status_code, 409)

    def test_separate_phase(self):
        j = self.order["job"]
        op = "target2-switch-814-v1"
        j.update(operation=op, issue=814, phase="connect", trial="f"*64, show="4"*64, journal="t2-connect-1")
        reservation = digest(encoded([TARGET, op, j["trial"], j["phase"]]))
        j["scope"] = digest(encoded([reservation, j["fence"], j["plan"], j["show"]]))
        self.bind()
        self.assertEqual(self.call("orders", self.order).status_code, 409)
        self.db.get("control", TARGET)["operations"].append(op)
        self.open()
        self.assertEqual(self.decide(), 200)
        self.assertEqual(self.exchange().status_code, 200)


if __name__ == "__main__":
    unittest.main()
