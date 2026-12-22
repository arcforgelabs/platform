from types import SimpleNamespace
from unittest.mock import patch
import unittest

import signer_publication as pub


class Admission(unittest.TestCase):
    def setUp(self):
        self.receipt = dict(start=100, run="31", source="b"*40, operation="create", approval="a"*64)
        self.dispatch = SimpleNamespace(run=31, source="b"*40, inputs=SimpleNamespace(
            grant=pub.PILOT, operation="create", plan_sha256="c"*64))
        self.bundle = {"private": "fixture"}
        self.terms = dict(run="31", source="b"*40, operation="create", approval="a"*64,
                          plan_sha256="c"*64, staff_sha256="d"*64, bundle_sha256=pub.digest(self.bundle))
        self.paths = pub.paths("31", "b"*40)
        self.sent = []
        self.lost = False
        self.observed = dict(data=self.terms, metadata=dict(version=1, destroyed=False))

    def send(self, method, path, body, headers):
        self.sent.append((method, path, pub.json.loads(body) if body else None))
        if self.lost and method == "POST":
            raise TimeoutError()

    def run_lane(self, lane, **kwargs):
        def execute(*args):
            return args[9]("private", self.receipt)
        with (patch.object(pub.cloud_task, "execute", execute), patch.object(pub.time, "time", return_value=110),
              patch.object(pub, "terms", return_value=self.terms), patch.object(pub, "HTTPSConnection") as connect):
            conn = connect.return_value
            conn.request.side_effect = self.send
            reply = conn.getresponse.return_value
            reply.status = 200
            reply.read.side_effect = lambda _: pub.canonical({"data": self.observed if self.sent[-1][0] == "GET"
                                                            else {"version": 1}})
            return pub.execute(lane, 1, None, {}, self.dispatch, None, self.receipt, None, None, None, None,
                               admission=self.terms, confirm=lambda *args: True, **kwargs)

    def test_conflicting_staff_terms(self):
        scope = dict(deploy=42, staff_entity_id="owner", github_run_attempt=1,
                     github_workflow=pub.WORKFLOW_PATH, source="a"*40)
        settings = dict(deploy=42, staff_entity_id="owner")
        receipt = self.receipt | dict(end=400, window=dict(deploy=42, entity="owner"))
        with patch.object(pub, "validated_record") as validator:
            for field, value in dict(deploy=43, staff_entity_id="other", github_run_attempt=True,
                                     github_workflow="other", source="b"*40).items():
                proof = pub.canonical(scope | {field: value})
                bundle = dict(expires_at=350, staff_proof=proof.decode(), plan_receipt=dict(source=scope["source"]),
                              runner_db={}, writer_db={}, plan_env={}, read_env={}, write_env={}, plan_pointer={})
                validator.return_value = bundle
                with self.assertRaises(Exception):
                    pub.terms(self.dispatch, {"entity": "owner"}, receipt, bundle,
                              pub.sha256(proof).hexdigest(), settings)
            validator.assert_not_called()

    def test_separation(self):
        with self.assertRaises(Exception):
            self.run_lane("verifier", bundle=self.bundle)
        self.assertFalse(self.sent)
        self.run_lane("verifier")
        self.run_lane("publisher", bundle=self.bundle)
        first, second = ("/v1/" + key for key in self.paths)
        self.assertEqual(self.sent, [("POST", first, dict(options={"cas": 0}, data=self.terms)),
                                     ("GET", first, None), ("POST", second, dict(options={"cas": 0}, data=self.bundle))])

    def test_wrong_admission_or_lost_reply(self):
        self.observed["metadata"]["version"] = 2
        with self.assertRaises(Exception):
            self.run_lane("publisher", bundle=self.bundle)
        self.observed["metadata"]["version"] = 1
        self.lost = True
        with self.assertRaises(TimeoutError):
            self.run_lane("publisher", bundle=self.bundle)
        self.assertEqual([r[0] for r in self.sent], ["GET", "GET", "POST"])


if __name__ == "__main__":
    unittest.main()
