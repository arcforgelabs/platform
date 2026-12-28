from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest

from github_plan import AUDIENCE, BAO, R2_BUCKET, R2_HOST, Refused, download_plan
from github_plan_role import configurations


GRANT = "706066c1-f59e-40fb-b927-42c5fa8e6f70"
PLAN = b"disposable plan fixture"
DIGEST = hashlib.sha256(PLAN).hexdigest()
ENV = {
    "GITHUB_RUN_ID": "12345",
    "GITHUB_RUN_ATTEMPT": "1",
    "ACTIONS_ID_TOKEN_REQUEST_URL": "https://pipelines.actions.githubusercontent.com/token?api-version=2",
    "ACTIONS_ID_TOKEN_REQUEST_TOKEN": "fixture-identity-request",
}


class Fixture:
    def __init__(self):
        self.requests = []
        self.plan = PLAN
        signed_at = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        signed_query = f"X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Date={signed_at}&X-Amz-Expires=30&X-Amz-Signature={'a' * 64}"
        self.pointer = {
            "grant_id": GRANT,
            "plan_sha256": DIGEST,
            "expires_at": int(time.time()) + 45,
            "download_url": f"https://{R2_HOST}/{R2_BUCKET}/plans/{GRANT}/{DIGEST}.tfplan?{signed_query}",
        }

    def open(self, request, timeout):
        self.requests.append(request)
        responses = {
            1: {"value": "fixture-jwt"},
            2: {"auth": {"client_token": "fixture-bao-token"}},
            3: {"data": {"data": self.pointer}},
        }
        index = len(self.requests)
        return io.BytesIO(self.plan if index == 4 else json.dumps(responses[index]).encode())


class GithubPlanTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.target = Path(directory.name) / "plan"
        self.fixture = Fixture()

    def fetch(self, env=ENV):
        download_plan(GRANT, DIGEST, self.target, environment=env, opener=self.fixture)

    def test_exact_read_uses_credential_only_at_its_issuer(self):
        self.fetch()
        identity, login, pointer, r2 = self.fixture.requests
        self.assertEqual(self.target.read_bytes(), PLAN)
        self.assertEqual(self.target.stat().st_mode & 0o777, 0o600)
        self.assertIn(f"audience={AUDIENCE}", identity.full_url)
        self.assertEqual(login.full_url, f"{BAO}/v1/auth/jwt-runner-canary-github/login")
        self.assertEqual(json.loads(login.data), {"role": "plan-12345", "jwt": "fixture-jwt"})
        self.assertEqual(pointer.full_url, f"{BAO}/v1/runner-canary/data/github-plans/12345")
        self.assertEqual(r2.get_method(), "GET")
        self.assertEqual(r2.header_items(), [])

    def test_wrong_host_wrong_object_or_expired_pointer_never_contacts_r2(self):
        for update in (
            {"download_url": "https://example.invalid/plan?fixture"},
            {"download_url": f"https://{R2_HOST}/wrong-object?fixture"},
            {"expires_at": int(time.time()) - 1},
        ):
            with self.subTest(update=update):
                self.fixture = Fixture()
                self.fixture.pointer.update(update)
                with self.assertRaises(Refused):
                    self.fetch()
                self.assertEqual(len(self.fixture.requests), 3)
                self.assertFalse(self.target.exists())

    def test_wrong_attempt_and_identity_endpoint_never_send_credentials(self):
        for update in (
            {"GITHUB_RUN_ATTEMPT": "2"},
            {"ACTIONS_ID_TOKEN_REQUEST_URL": "https://actions.githubusercontent.com.example.invalid/token"},
        ):
            with self.subTest(update=update), self.assertRaises(Refused):
                self.fetch(ENV | update)
        self.assertEqual(self.fixture.requests, [])

    def test_digest_mismatch_leaves_no_saved_plan(self):
        self.fixture.plan = b"unexpected plan"
        with self.assertRaises(Refused):
            self.fetch()
        self.assertFalse(self.target.exists())

    def test_presigned_url_cannot_outlive_the_pointer(self):
        signed_url = self.fixture.pointer["download_url"]
        for url in (signed_url.replace("Expires=30", "Expires=60"), signed_url + "&X-Amz-Expires=30"):
            with self.subTest(url=url):
                self.fixture = Fixture()
                self.fixture.pointer["download_url"] = url
                with self.assertRaises(Refused):
                    self.fetch()
                self.assertEqual(len(self.fixture.requests), 3)

    def test_protected_role_requires_verified_compute(self):
        for other in ("blacksmith", "boat", "local", "self-hosted", "auto"):
            for operation in (None, "create", "reconcile"):
                with self.assertRaises(ValueError):
                    configurations("12345", "a" * 40, other, operation=operation)
        role, policy = configurations("12345", "a" * 40, "github")
        self.assertEqual(role["bound_subject"],
                         "repo:arcforgelabs@283047083/platform@1409878220:environment:runner-canary-production")
        self.assertEqual(role["bound_claims"]["workflow_sha"], "a" * 40)
        self.assertEqual(role["bound_claims"]["run_attempt"], "1")
        self.assertEqual(role["bound_claims"]["runner_environment"], "github-hosted")
        self.assertEqual(role["token_policies"], ["runner-canary-plan-12345"])
        self.assertEqual(policy, 'path "runner-canary/data/github-plans/12345" {\n  capabilities = ["read"]\n}\n')


if __name__ == "__main__":
    unittest.main()
