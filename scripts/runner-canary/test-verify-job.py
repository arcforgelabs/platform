"""The protected check may read its plan and prove an isolated database login only."""
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, main
from unittest.mock import patch

import verify_job as v
from writer import Refused as WriterRefused
import writer_release as release
from github_plan import R2_HOST, R2_BUCKET, Refused
from github_writer_dispatch import REPOSITORY, WORKFLOW_PATH

NOW = 1000
DATA = b"private plan"
DIGEST = hashlib.sha256(DATA).hexdigest()
GRANT = release.PILOT
SHA = "d"*40
RUN = "12345678"
USER = "pscale_api_example"
HOST = "test.psdb.cloud"
PROBE = hashlib.sha256((USER + ".branch123456").encode()).hexdigest()
ENTRY = (GRANT, DIGEST, "verify", "github", 2059, "f"*64, NOW-1, NOW+300)
ENV = dict(PROBE_END="1250", PROBE_SHA256=PROBE, GITHUB_REPOSITORY=REPOSITORY, GITHUB_REF="refs/heads/main", GITHUB_EVENT_NAME="workflow_dispatch",
           GITHUB_RUN_ATTEMPT="1", GITHUB_SHA=SHA, GITHUB_RUN_ID=RUN, OPERATION="verify", COMPUTE="github",
           GITHUB_WORKFLOW_REF=f"{REPOSITORY}/{WORKFLOW_PATH}@refs/heads/main", GITHUB_WORKFLOW_SHA=SHA,
           GITHUB_JOB="writer", GRANT=GRANT, PLAN_SHA256=DIGEST, RUNNER_ENVIRONMENT="github-hosted",
           ACTIONS_ID_TOKEN_REQUEST_TOKEN="test", ACTIONS_ID_TOKEN_REQUEST_URL="https://example.invalid/",
           RUNNER_CANARY_JOBS_HOST=HOST)


class AccessProof(TestCase):
    def setUp(self):
        self.clock = self.enterContext(patch("time.time", return_value=NOW))
        self.enterContext(patch.object(release, "VERIFY_LOGINS", (PROBE, "1"*64)))
        self.enterContext(patch.object(release, "ISSUER_QUALIFICATION", ENTRY[5]))
        self.enterContext(patch.object(release, "DELEGATION_SHA256", "2"*64))
        self.enterContext(patch.object(release, "RELEASES", (ENTRY,)))
        self.enterContext(patch.object(v, "oidc_url", return_value="https://example.invalid"))
        self.identity = self.enterContext(patch.object(v, "metadata", return_value={"value": "fixture"}))
        self.fetch = self.enterContext(patch.object(v, "fetch", return_value=DATA))
        self.row = dict(run=RUN, source=SHA, grant=GRANT, plan_sha256=DIGEST, operation="verify",
                        staff_sha256="4"*64, expires_at=1200, challenge="5"*64,
                        plan_pointer=dict(expires_at=1200, grant_id=GRANT, plan_sha256=DIGEST,
                            download_url=f"https://{R2_HOST}/{R2_BUCKET}/plans/{GRANT}/{DIGEST}.tfplan?"
                            f"X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Date=19700101T001640Z&X-Amz-Expires=180&X-Amz-Signature={'a'*64}"),
                        probe_db=dict(host=HOST, user=USER+".branch123456", password="private-test"))
        self.login = self.enterContext(patch.object(v, "custody", return_value=self.row))
        self.sql = self.enterContext(patch("subprocess.run", return_value=SimpleNamespace(
            stdout=f"{USER}|{USER}|runner_canary|on|f|f\n".encode())))

    def test_read_only(self):
        result = v.run(ENV, object())
        self.assertEqual(set(result), {"run", "source", "proof"})
        self.assertEqual(result["run"], RUN)
        self.assertNotIn("private", json.dumps(result))
        self.assertEqual(self.login.call_args.kwargs["operation"], "verify")
        self.assertEqual(self.sql.call_count, 1)
        argv = self.sql.call_args.args[0]
        self.assertEqual(argv[0], "/usr/bin/psql")
        self.assertTrue(argv[-1].startswith("SELECT session_user"))
        self.assertNotIn(";", argv[-1])
        self.assertFalse(Path(self.sql.call_args.kwargs["env"]["PGPASSFILE"]).exists())

    def test_no_fallback(self):
        for modifier in (dict(VERIFY_LOGINS=()), dict(VERIFY_LOGINS=(PROBE, PROBE)), dict(DELEGATION_SHA256=None), dict(ISSUER_QUALIFICATION=None), dict(RELEASES=()),
                         dict(RELEASES=(ENTRY, (*ENTRY[:2], "create", *ENTRY[3:])))):
            with patch.multiple(release, **modifier), self.assertRaises(ValueError):
                v.run(ENV, object())
        for drift in (dict(OPERATION="create"), dict(GITHUB_RUN_ATTEMPT="2"), dict(GITHUB_WORKFLOW_SHA="1"*40),
                      dict(COMPUTE="blacksmith"), dict(GITHUB_JOB="other"), dict(RUNNER_ENVIRONMENT="self-hosted")):
            with self.assertRaises((Refused, WriterRefused)):
                v.run(ENV | drift, object())
        self.identity.assert_not_called()

    def test_bad_data(self):
        for drift in (dict(probe_db=self.row["probe_db"] | {"user": USER+".branch000000"}),
                      dict(probe_db=self.row["probe_db"] | {"user": "pscale_api_other.branch123456"}),
                      dict(expires_at=ENTRY[-1]+1), dict(expires_at=1251), dict(expires_at=NOW), dict(writer_db={}), dict(write_env={}), dict(grant="another"),
                      dict(probe_db=self.row["probe_db"] | {"host": "another.psdb.cloud"})):
            self.login.return_value = self.row | drift
            with self.assertRaises(Refused):
                v.run(ENV, object())
        self.login.return_value = self.row
        self.fetch.return_value = b"wrong"
        with self.assertRaises(Refused):
            v.run(ENV, object())
        self.sql.assert_not_called()
        self.fetch.return_value = DATA
        self.sql.return_value.stdout = f"{USER}|{USER}|runner_canary|on|t|f\n".encode()
        with self.assertRaises(Refused):
            v.run(ENV, object())

    def test_preflight_deadline(self):
        for end in ("", "1000", "1301", "not a time"):
            with self.assertRaises(ValueError):
                release.check(*ENTRY[:4], NOW, probe=PROBE, probe_end=end)
        self.assertEqual(release.check(*ENTRY[:4], NOW, probe=PROBE, probe_end="1250"), ENTRY[5])
        workflow = (Path(__file__).resolve().parents[2] / WORKFLOW_PATH).read_text()
        _, jobs = workflow.split("\n  release:\n", 1)
        private, jobs = jobs.split("\n  static_release:\n", 1)
        static, writer = jobs.split("\n  writer:\n", 1)
        action = "uses: tailscale/github-action@"
        verify = "inputs.operation == 'verify' || inputs.operation == 'reconcile'"
        writes = "inputs.operation == 'create' || inputs.operation == 'remove'"
        deadline = "PROBE_END: " + "${{ inputs.probe_end }}"
        guard = "run: python3 -I -B scripts/runner-canary/writer_release.py"
        self.assertIn(verify, static)
        self.assertNotIn(action, static)
        self.assertIn(writes, private)
        self.assertNotIn(verify, private)
        self.assertEqual(private.count(action), 1)
        before, private_join, verify_join = writer.split(action)
        self.assertIn(writes, private_join.split("with:", 1)[0])
        self.assertNotIn(verify, private_join.split("with:", 1)[0])
        self.assertIn(verify, verify_join.split("with:", 1)[0])
        # Both checks for the probe must precede its own network connection.
        for stage in (static, before + private_join, private):
            self.assertEqual(stage.count(guard), 1)
            self.assertEqual(stage.split(guard, 1)[0].count(deadline), 1)

    def test_expires_in_flight(self):
        def late(*args, **kwargs):
            self.clock.return_value = ENTRY[-1]
            return {"value": "fixture"}
        self.identity.side_effect = late
        with self.assertRaises(ValueError):
            v.run(ENV, object())
        self.login.assert_not_called()
        self.fetch.assert_not_called()
        self.sql.assert_not_called()

    def test_expires_during_plan(self):
        def late(*args, **kwargs):
            self.clock.return_value = self.row["plan_pointer"]["expires_at"]
            return DATA
        self.fetch.side_effect = late
        with self.assertRaises(Refused):
            v.run(ENV, object())
        self.sql.assert_not_called()

    def test_publisher_matches_approval_and_caps_deadlines(self):
        terms = SimpleNamespace(operation="verify", grant=GRANT, plan_sha256=DIGEST, probe_sha256=PROBE,
                                probe_end=ENV["PROBE_END"])
        dispatch = SimpleNamespace(inputs=terms, run=int(RUN), source=SHA)
        receipt = dict(end=1250, approval="b"*64)
        admission = dict(operation="verify", run=RUN, source=SHA, approval=receipt["approval"],
                         plan_sha256=DIGEST, probe=PROBE, end=1250, staff_sha256="4"*64)
        writes = []

        def api(method, path, token, body=None):
            if method == "GET":
                return {"data": {"metadata": {"version": 1}, "data": admission}}
            writes.append((method, path, body["options"]["cas"]))
            return {"data": {"version": 1}}

        def publish(row):
            v.publish(dispatch, None, None, receipt, api, "inspect", "publish", "4"*64, row)

        with patch("job_delegation.verify_admission", return_value=("admission", "proof")):
            for drift in (dict(expires_at=1251), dict(staff_sha256="5"*64), dict(source="9"*40),
                          dict(operation="create"), dict(plan_pointer=self.row["plan_pointer"] | {"expires_at": 1300})):
                with self.assertRaises(Refused):
                    publish(self.row | drift)
            self.assertEqual(writes, [])
            publish(self.row)
            self.assertEqual(writes, [("POST", "proof", 0)])

    def test_execute_step_excluded(self):
        workflow = (Path(__file__).resolve().parents[2] / WORKFLOW_PATH).read_text()
        self.assertIn("if: inputs.operation == 'verify'", workflow)
        self.assertIn("if: inputs.operation == 'create' || inputs.operation == 'reconcile'", workflow)


if __name__ == "__main__":
    main()
