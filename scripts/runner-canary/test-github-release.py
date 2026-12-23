"""GitHub process checks with synthetic readback, no network or credentials."""
from dataclasses import replace
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import json
import sys
import time
import unittest
from unittest.mock import Mock, patch
from reply_drop import FIREWALL, INSTANCE

import github_release as gate
import github_writer as writer
import github_writer_dispatch as gh
import hosted_removal as removal
import release_snapshot as rs
from supervised_install import digest
import writer_release as pins


class WorkflowReader(unittest.TestCase):
    def test_no_approval_reader_no_network_or_token_retention(self):
        env = {"OPERATION": "create", "WRITER_EVIDENCE_TOKEN": "synthetic"}
        with patch.multiple(gate, READ=None, GET=None), patch("github_evidence.reader") as reader:
            gate.configure_job(env)
            reader.assert_not_called()
            self.assertTrue(gate.static_mode())
            self.assertNotIn("WRITER_EVIDENCE_TOKEN", env)

    def test_only_supplied_review_can_enable_readback(self):
        with patch.multiple(gate, READ=lambda *args: None, GET=None):
            with self.assertRaises(RuntimeError):
                gate.configure_job({"OPERATION": "create"})
            self.assertIsNone(gate.GET)
            env = {"OPERATION": "remove", "WRITER_EVIDENCE_TOKEN": "synthetic"}
            gate.configure_job(env)
            self.assertNotIn("WRITER_EVIDENCE_TOKEN", env)
            with self.assertRaises(RuntimeError):
                gate.GET("actions/runs/1/logs")

    def test_scope(self):
        workflow = (Path(__file__).resolve().parents[2] / ".github/workflows/runner-canary-write.yml").read_text()
        self.assertEqual(workflow.count("      actions: read\n      pull-requests: read\n"), 3)
        self.assertEqual(workflow.count("          WRITER_EVIDENCE_TOKEN:"), 3)
        self.assertEqual(workflow.count("      id-token: write"), 2)
        release, writer = workflow.split("\n  writer:\n")
        release, static = release.split("\n  static_release:\n")
        self.assertIn("if: >-\n      (inputs.operation == 'create' || inputs.operation == 'remove') &&", release)
        self.assertIn("if: >-\n      (inputs.operation == 'verify' || inputs.operation == 'reconcile') &&", static)
        self.assertNotIn("id-token:", static)
        self.assertNotIn("tailscale/", static)
        self.assertNotIn("WRITER_EVIDENCE_TOKEN", static)
        for job in (release, static, writer):
            self.assertEqual(job.count("python3 -I -B scripts/runner-canary/writer_release.py"), 1)
            self.assertIn("github.ref == 'refs/heads/main' && github.run_attempt == 1", job)
            self.assertIn("vars.RUNNER_CANARY_WRITER_ACCESS == 'enabled'", job)
        self.assertIn("needs: [release, static_release]", writer)
        self.assertEqual(writer.split("    if: >-\n", 1)[1].split("      github.repository", 1)[0],
                         """      (!cancelled()) &&
      (
        ((inputs.operation == 'create' || inputs.operation == 'remove') &&
          needs.release.result == 'success' && needs.release.outputs.issuer != '' &&
          needs.static_release.result == 'skipped') ||
        ((inputs.operation == 'verify' || inputs.operation == 'reconcile') &&
          needs.static_release.result == 'success' && needs.static_release.outputs.issuer != '' &&
          needs.release.result == 'skipped')
      ) &&
""")
        action = "tailscale/github-action@064b10558093f38325e838ddea35486bdc6b1d5c"
        guard = action + " # v4\n        if: inputs.operation == 'create' || inputs.operation == 'remove'"
        for job, tags in ((release, "tag:writer-proof"), (writer, "tag:runner-canary-plan,tag:writer-proof")):
            self.assertEqual(job.count(guard), 1)
            self.assertLess(job.index(guard), job.index("tags: " + tags))
            self.assertLess(job.index("tags: " + tags), job.index("writer_release.py"))
        self.assertNotIn("tag:runner-canary-plan", release)
        self.assertNotIn("WRITER_TAILSCALE_CLIENT_ID", release)
        self.assertIn('test "$CLIENT_ID" != "$PROOF_ID"', writer)
        self.assertIn('test "$AUDIENCE" != "$PROOF_AUD"', writer)
        self.assertIn(action + " # v4\n        if: inputs.operation == 'verify' || inputs.operation == 'reconcile'", writer)
        self.assertEqual(writer.count(action), 2)
        self.assertEqual(workflow.count("          persist-credentials: false"), 3)
        self.assertIn("export -n WRITER_EVIDENCE_TOKEN", workflow)


class GitHub(unittest.TestCase):
    def setUp(self):
        self.fixture = import_module("test-release-snapshot").Sequence()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        self.enterContext(patch.multiple(pins, DELEGATION_SHA256=digest(self.fixture.installed),
                                        ISSUER_QUALIFICATION=self.fixture.installed["qualification"]))
        self.enterContext(patch.multiple(gate, READ=lambda run, source: self.approval, GET=self.fixture.api.get))
        self.begin("create")

    def begin(self, operation):
        self.fixture.begin(operation)
        source, installed, terms, deploy, *rest = self.fixture.args
        scope = digest(dict(source=source, delegation=digest(installed), inputs=vars(terms)))
        review = rs.Review(scope, deploy, *rest, self.fixture.data["database"])
        fixture = import_module("test-github-writer-dispatch")
        pages = fixture.Fixture().pages
        number = fixture.RUN + int(operation == "remove")
        self.run = pages.pop(fixture.RUN_PATH)
        self.run.update(head_sha=source, status="in_progress", id=number)
        pages[f"actions/runs/{number}"] = self.run
        self.fixture.responses.update(pages)
        self.job = gh.Dispatch(number, source, terms, gh.protected_environment(gate.GET))
        self.approval = gate.Approval(self.job, review)
        self.env = dict(GITHUB_REPOSITORY=gh.REPOSITORY, GITHUB_REF="refs/heads/main",
                        GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_RUN_ATTEMPT="1",
                        GITHUB_RUN_ID=str(self.job.run), GITHUB_SHA=source, GITHUB_WORKFLOW_SHA=source,
                        GITHUB_WORKFLOW_REF=f"{gh.REPOSITORY}/{gh.WORKFLOW_PATH}@refs/heads/main",
                        GITHUB_JOB="writer", RUNNER_ENVIRONMENT="github-hosted",
                        OPERATION=operation, GRANT=pins.PILOT, COMPUTE="github", PLAN_SHA256=terms.plan_sha256)

    def production(self, worker, commit):
        fields = dict(label="pilot", region="ap-southeast", type="g6-standard-1")
        scope = dict(linode_label=fields["label"], linode_region=fields["region"],
                     linode_size=fields["type"], expires_at=int(time.time())+60)
        relay = writer._create_relay(self.env, str(self.job.run), pins.PILOT, self.job.inputs.plan_sha256,
                                      worker, "fixture", scope, commit)
        relay.forward = Mock(return_value=(200, b'{"id":61}'))
        relay.route("POST", FIREWALL, "Bearer fixture", b'{"label":"pilot-fw","rules":{"inbound_policy":"DROP"}}')
        self.body = json.dumps(dict(fields, id=901)).encode()
        self.payload = json.dumps(dict(fields, firewall_id=61)).encode()
        relay.forward.return_value = (201, self.body)
        return relay

    def test_production_receipt_before_ack_and_exact_get(self):
        with gate.bind(self.env, "writer") as worker:
            def commit(identity):
                self.assertEqual(identity, 901)
                self.assertIsNone(relay.acknowledged)
                return True
            relay = self.production(worker, commit)
            path = INSTANCE + "/901"
            self.assertEqual(relay.route("GET", path, "Bearer fixture")[0], 403)
            self.assertEqual(relay.route("POST", INSTANCE, "Bearer fixture", self.payload), (201, self.body))
            self.assertEqual(relay.route("POST", INSTANCE, "Bearer fixture", self.payload)[0], 409)
            for bad in (INSTANCE, path+"/ips", path+"?query=1", INSTANCE+"/902"):
                self.assertEqual(relay.route("GET", bad, "Bearer fixture")[0], 403)
            relay.forward.return_value = (200, self.body)
            self.assertEqual(relay.route("GET", path, "Bearer fixture"), (200, self.body))
            self.assertEqual(relay.forward.call_count, 3)
            relay.forward.return_value = (200, self.body.replace(b"901", b"902"))
            with self.assertRaises(writer.Refused):
                relay.route("GET", path, "Bearer fixture")
            self.assertTrue(relay.uncertain)

    def test_production_refuses_uncertain_receipts_and_stale_jobs(self):
        with gate.bind(self.env, "writer") as worker:
            with self.assertRaises(writer.Refused):
                self.production(None, Mock())
            for result in (False, None, 1):
                commit = Mock(return_value=result)
                relay = self.production(worker, commit)
                for _ in range(2):
                    with self.assertRaises(writer.Refused):
                        relay.route("POST", INSTANCE, "Bearer fixture", self.payload)
                commit.assert_called_once_with(901)
                self.assertIsNone(relay.acknowledged)
                self.assertEqual(relay.forward.call_count, 2)
            relay = self.production(worker, Mock())
        with self.assertRaises(writer.Refused):
            relay.route("POST", INSTANCE, "Bearer fixture", self.payload)
        self.assertEqual(relay.forward.call_count, 1)

    def test_production_denies_ambiguous_provider_identity(self):
        with gate.bind(self.env, "writer") as worker:
            for change in ("duplicate", "accepted", "wrong-region"):
                commit = Mock(return_value=True)
                relay = self.production(worker, commit)
                if change == "duplicate":
                    relay.forward.return_value = (201, b'{"id":9,' + self.body[1:])
                elif change == "accepted":
                    relay.forward.return_value = (202, self.body)
                else:
                    relay.forward.return_value = (201, self.body.replace(b"ap-southeast", b"other"))
                try:
                    self.assertEqual(relay.route("POST", INSTANCE, "Bearer fixture", self.payload)[0], 502)
                except writer.Refused:
                    self.assertTrue(relay.uncertain)
                commit.assert_not_called()
                self.assertIsNone(relay.acknowledged)
                self.assertEqual(relay.forward.call_count, 2)

    def test_same_delegation_new_release(self):
        pin = pins.DELEGATION_SHA256
        for operation in ("create", "remove"):
            self.begin(operation)
            for job in ("release", "writer"):
                self.assertEqual(gate.preflight(self.env | dict(GITHUB_JOB=job)), pins.ISSUER_QUALIFICATION)
            with gate.bind(self.env, "writer") as worker:
                run, plan = str(self.job.run), self.job.inputs.plan_sha256
                if operation == "create":
                    self.assertIs(writer.reviewed_create(self.env, run, pins.PILOT, plan), worker)
                else:
                    self.assertEqual(removal.runner_identity(self.env), (run, self.job.source))
                    job = removal.runner_dispatch(self.job.source)
                    self.assertIs(removal.current(plan, int(time.time()) + 60, dispatch=job), worker)
                    self.assertEqual(worker.REMOVAL_DATABASE_SHA256, self.fixture.database)
                self.assertEqual(pin, pins.DELEGATION_SHA256)
            self.assertIs(pins.current(self.job.source), pins)
            self.assertFalse(worker.open)

    def test_deny_before_identity(self):
        for capability in ("GET", "READ"):
            with patch.object(gate, capability, None), self.assertRaises(RuntimeError):
                gate.preflight(self.env)
        with patch.object(writer, "metadata") as fetch, self.assertRaises(RuntimeError):
            writer.custody(None, self.env, str(self.job.run), "create")
        fetch.assert_not_called()
        for change in (dict(OPERATION="verify"), dict(PROBE_SHA256="a"*64), dict(COMPUTE="blacksmith"),
                       dict(GITHUB_RUN_ATTEMPT="2"), dict(GITHUB_RUN_ID="1"),
                       dict(GITHUB_WORKFLOW_SHA="c"*40), dict(PLAN_SHA256="d"*64)):
            with self.assertRaises((RuntimeError, ValueError)):
                gate.preflight(self.env | change)

    def test_wrong_review_or_run(self):
        self.approval = replace(self.approval, review=replace(self.approval.review, scope="b"*64))
        with self.assertRaises(RuntimeError):
            gate.preflight(self.env)
        for change in (dict(status="completed"), dict(run_attempt=2), dict(head_sha="b"*40), dict(id=1)):
            self.begin("remove")
            self.run.update(change)
            with self.assertRaises(RuntimeError):
                gate.preflight(self.env)
        self.begin("remove")
        self.fixture.responses["actions/runs/2"]["conclusion"] = "failure"
        with self.assertRaises(RuntimeError):
            gate.preflight(self.env)

    def test_revoked_worker(self):
        with gate.bind(self.env, "writer"), patch.object(gate, "READ", return_value=None):
            with patch.object(writer, "metadata") as fetch, self.assertRaises(RuntimeError):
                writer.custody(None, self.env, str(self.job.run), "create")
            fetch.assert_not_called()
        self.begin("remove")
        with gate.bind(self.env, "writer"):
            self.fixture.responses["commits/main"]["sha"] = "a"*40
            with patch.object(removal, "metadata") as fetch, self.assertRaises(RuntimeError):
                removal.receive(self.env, None)
            fetch.assert_not_called()

    def test_preflight_and_worker_bound_to_same_order(self):
        import os
        import runpy
        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "output"
            for job in ("release", "writer"):
                with (patch.dict(os.environ, dict(self.env, GITHUB_JOB=job, GITHUB_OUTPUT=str(output),
                                                  WRITER_EVIDENCE_TOKEN="synthetic"), clear=True),
                      patch("github_evidence.reader", return_value=self.fixture.api.get),
                      patch.object(gate, "GET", None),
                      patch.object(sys, "path", list(sys.path))):
                    runpy.run_path(str(Path(pins.__file__)), run_name="__main__")
            self.assertEqual(output.read_text().splitlines(), ["issuer=" + pins.ISSUER_QUALIFICATION] * 2)
        self.approval = replace(self.approval, dispatch=replace(self.job, run=701))
        with self.assertRaises(RuntimeError), gate.bind(self.env, "writer"):
            self.fail("different run accepted")

    def test_static_mode_is_explicit_and_exact(self):
        for op in ("create", "remove"):
            self.begin(op)
            data = self.fixture.data
            row = (pins.PILOT, data["plan"], op, "github", data["deploy"],
                   data["qualification"], data["start"], data["end"])
            with (patch.multiple(gate, READ=None, GET=None),
                  patch.multiple(pins, RELEASES=(row,), REMOVAL_DATABASE_SHA256=data["database"],
                                 REMOVAL_OBSERVATION_SHA256=data["observation"])):
                self.assertEqual(gate.preflight(self.env), data["qualification"])
                with gate.bind(self.env, "writer") as binding:
                    self.assertIsNone(binding)
                    run = str(self.job.run)
                    if op == "create":
                        self.assertIsNone(writer.reviewed_create(self.env, run, pins.PILOT, data["plan"]))
                    else:
                        self.assertEqual(removal.runner_identity(self.env), (run, self.job.source))
                with self.assertRaises(ValueError):
                    gate.preflight(self.env | {"PLAN_SHA256": "f"*64})
                for get, read in ((None, lambda *_: None), (self.fixture.api.get, None),
                                  (self.fixture.api.get, lambda *_: self.approval)):
                    with patch.multiple(gate, GET=get, READ=read), self.assertRaises(RuntimeError):
                        gate.preflight(self.env)

    def test_reader_failure_never_retries_static(self):
        with (patch.object(gate, "READ", side_effect=TimeoutError),
              patch.object(pins, "check") as legacy, self.assertRaises(TimeoutError)):
            gate.preflight(self.env)
        legacy.assert_not_called()

    def test_isolated_preflight_disabled(self):
        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "output"
            for op in ("create", "remove"):
                result = subprocess.run([sys.executable, "-I", "-B", str(Path(pins.__file__))],
                                        env=dict(self.env, OPERATION=op, GITHUB_OUTPUT=str(output)),
                                        capture_output=True, text=True, timeout=10)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stderr.strip(), "Writer release unconfirmed")
                self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
