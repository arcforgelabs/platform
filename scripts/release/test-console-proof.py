"""Offline transport fixtures for the protected Console job."""
from hashlib import sha256
import json
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

reader = runpy.run_path(str(Path(__file__).with_name("console_proof.py")))
check = reader["check"]


class ProofTests(unittest.TestCase):
    def setUp(self):
        self.env = dict(DEADLINE="1800000055", GITHUB_RUN_ID="12345", GITHUB_SHA="a"*40, GITHUB_WORKFLOW_SHA="a"*40,
                        GITHUB_WORKFLOW_REF="arcforgelabs/platform/.github/workflows/console-delivery.yml@refs/heads/main",
                        GITHUB_REPOSITORY_ID="1409878220", GITHUB_REPOSITORY_OWNER_ID="283047083",
                        GITHUB_REPOSITORY="arcforgelabs/platform", GITHUB_JOB="authorize",
                        GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_RUN_ATTEMPT="1",
                        GITHUB_REF="refs/heads/main", RUNNER_ENVIRONMENT="github-hosted",
                        ACTIONS_ID_TOKEN_REQUEST_URL="https://test.actions.githubusercontent.com/token",
                        ACTIONS_ID_TOKEN_REQUEST_TOKEN="fixture", ORDER="b"*64, EXPECTED_ORDER="b"*64)
        self.auth = dict(client_token="fixture-service", renewable=True, token_type="service",
                         policies=["console-delivery-2059-12345"], token_policies=["console-delivery-2059-12345"],
                         lease_duration=60)
        self.proof = dict(scope_sha256="b"*64, workflow_sha="a"*40, run_id="12345",
                          challenge_sha256="c"*64, expires_at="1800000050")
        self.meta = dict(version=1, destroyed=False, deletion_time="")
        self.calls = []

    def fetch(self, opener, url, stage, *, headers, payload=None):
        self.calls.append(url)
        if len(self.calls) == 1:
            self.assertEqual(url, "https://test.actions.githubusercontent.com/token?audience=arcforge-console-delivery-2059")
            self.assertEqual(headers, {"Authorization": "Bearer fixture"})
            return b'{"value":"fixture-jwt"}'
        root = "https://prod-forge-openbao.tail652898.ts.net:8200/v1/"
        if len(self.calls) == 2:
            self.assertEqual(url, root + "auth/jwt-console-delivery/login")
            self.assertEqual(json.loads(payload), {"role":"job-12345","jwt":"fixture-jwt"})
            return json.dumps(dict(auth=self.auth)).encode()
        self.assertIsNone(payload)
        self.assertEqual(url, root + "console-delivery-2059/data/12345?version=1")
        self.assertEqual(headers, {"X-Vault-Token":"fixture-service"})
        return json.dumps(dict(data=dict(metadata=self.meta, data=self.proof))).encode()

    def read(self):
        self.calls.clear()
        with patch.dict(check.__globals__, {"fetch": self.fetch}), patch("time.time", return_value=1800000000):
            return check(self.env)

    def test_only_digest_of_one_exact_proof(self):
        expected = sha256(json.dumps(self.proof, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        self.assertEqual(self.read(), expected)
        self.assertEqual(len(self.calls), 3)

    def test_wrong_job_never_contacts_identity_service(self):
        for field, value in [("GITHUB_JOB", "other"), ("GITHUB_RUN_ATTEMPT", "2"), ("GITHUB_WORKFLOW_SHA", "d"*40),
                             ("RUNNER_ENVIRONMENT", "self-hosted"), ("ORDER", "0"*64), ("GITHUB_RUN_ID", "1/2")]:
            with self.subTest(field=field), patch.dict(self.env, {field: value}):
                with self.assertRaises(ValueError):
                    self.read()
                self.assertEqual(self.calls, [])

    def test_excess_grant_stops_before_private_read(self):
        for delta in [dict(token_type="batch"), dict(renewable="false"), dict(lease_duration=61),
                      dict(identity_policies=["extra"]), dict(policies=["default"]), dict(token_policies=[])]:
            with self.subTest(delta=delta), patch.dict(self.auth, delta):
                with self.assertRaises(ValueError):
                    self.read()
                self.assertEqual(len(self.calls), 2)

    def test_foreign_replaced_or_expired_proof(self):
        for obj, delta in [(self.meta, dict(version=2)), (self.meta, dict(destroyed=True)),
                           (self.proof, dict(scope_sha256="0"*64)), (self.proof, dict(run_id="67890")),
                           (self.proof, dict(expires_at="1800000000")), (self.proof, dict(expires_at="1800000056")),
                           (self.proof, dict(challenge_sha256="bad")), (self.proof, dict(extra="unexpected"))]:
            with self.subTest(delta=delta), patch.dict(obj, delta):
                with self.assertRaises(ValueError):
                    self.read()
                self.assertEqual(len(self.calls), 3)
