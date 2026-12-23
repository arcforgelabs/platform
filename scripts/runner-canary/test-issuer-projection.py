"""Private issuer-only checks. No provider access, real plans, credentials or SQL."""
from dataclasses import asdict, replace
from importlib import import_module
import json
import os
import socket
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import cloud_connect
import cloud_listener as listener
import issuer_projection as mod
from supervised_install import canonical, digest


class Projection(unittest.TestCase):
    def setUp(self):
        self.fixture = f = import_module("test-issuer-service").Boundary()
        self.addCleanup(f.doCleanups)
        f.setUp()
        installed = f.case.fixture.installed
        installed.update(keys=dict.fromkeys(cloud_connect.SERVICES, "public"), approval="8"*64)
        self.enterContext(patch.object(mod.writer_release, "DELEGATION_SHA256", digest(installed)))
        f.begin("create")
        self.enterContext(patch.object(mod.issuer, "INSTALLATION", f.config))
        self.local = SimpleNamespace(current=Mock(return_value=True), load=lambda: self.scope)
        self.enterContext(patch.object(mod, "PREVIEW", self.local))
        self.use_fixture()

    def use_fixture(self):
        case = self.fixture.case
        job, installed, receipt, _ = case.args
        self.scope = mod.Scope(job, case.approval.review, case.approval.key, installed, receipt, case.inputs)

    def project(self):
        raw = mod.read("1"*64)
        self.assertNotIn(b"plan_path", raw)
        self.assertNotIn(b"checkout", raw)
        self.assertNotIn(b"resource_changes\"", raw)
        self.assertNotIn(b"saved", raw)
        self.assertNotIn(b"journal", raw)
        self.assertNotIn(b"inspect_saved", raw)
        self.assertNotIn(b"request_sha256", raw)
        self.fixture.case.create.assert_not_called()
        self.fixture.case.remove.assert_not_called()
        inputs = json.loads(raw)["inputs"]
        s = self.scope
        wire = dict(dispatch=asdict(s.dispatch), node=1, receipt=s.receipt, installed=s.installed,
                    key=s.key, inputs=inputs)
        with cloud_connect.connect("requester", wire, Mock()) as worker:
            self.assertEqual(worker.inputs, inputs)
        return inputs

    def test_create_and_drift(self):
        expected = json.loads(self.fixture.case.args[3])
        expected.pop("request_sha256")
        self.assertEqual(self.project()["terms"], expected)
        with patch.object(mod.gh.subprocess, "run", return_value=SimpleNamespace(returncode=1)):
            with self.assertRaises(Exception):
                mod.read("1"*64)
        self.scope.inputs["plan_path"].write_bytes(b"different")
        with self.assertRaises(Exception):
            mod.read("1"*64)

    def test_requester_binding(self):
        s = self.scope
        raw = mod.read("1"*64)
        host = SimpleNamespace(owner=object(), receipt=s.receipt, job=s.dispatch, current=lambda: True,
                               authority=SimpleNamespace(installed=s.installed),
                               hub=SimpleNamespace(_common=dict(key=dict(s.key))), start=mod.time.monotonic())
        with patch.object(listener.secrets, "token_hex", return_value="1"*64), \
                patch.object(listener, "_issuer", return_value=raw):
            inputs = listener._Run._projection(host)
            schedule = listener._Run._projected_schedule(host, dict(voter=1), inputs, Mock())
            self.assertEqual(schedule("input", 1)[2]()["inputs"], inputs)
            host.hub._common["key"]["fence"] = "b"*64
            with self.assertRaises(Exception):
                listener._Run._projection(host)
        for extra in ("saved", "terms_override", "journal", "checkout", "inspect_saved"):
            with self.assertRaises(Exception):
                mod.removal.projected(s.dispatch, s.installed, s.key, s.receipt, inputs | {extra: "x"})
        self.local.current.return_value = False
        with self.assertRaises(Exception):
            mod.read("1"*64)

    def test_untrusted_peer_never_receives_a_challenge(self):
        left, right = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        with left, right, patch.object(listener, "account", return_value=os.geteuid()):
            left.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
            with self.assertRaises(Exception):
                listener._issuer(SimpleNamespace(requester_socket=left), "a"*64)
            self.assertEqual(right.recv(512), b"")

    def removal_fixture(self):
        f = self.fixture
        original = self.scope
        run = str(original.dispatch.run)
        f.retain(original.receipt)
        issuer = f.case.private
        receipt = digest(original.receipt)
        for name in ("operation-create", "confirmed-create", "run-" + run):
            path = issuer / name
            path.write_bytes(canonical(dict(operation="create", run=int(run),
                                            evidence=dict(delegation=f.config.delegation, receipt=receipt))))
            path.chmod(0o600)
        trial = import_module("test-pilot-removal").Removal()
        self.addCleanup(trial.doCleanups)
        trial.setUp()
        f.begin("remove")
        case, fixture = f.case, f.case.fixture
        job = case.args[0]
        prior = trial.live
        prior.update(delegation=f.config.delegation, run=run)
        prior["staff_request"].update(source="b"*40, github_run_id=run, github_workflow_sha=original.dispatch.source,
            github_run_attempt=1, github_workflow=mod.gh.WORKFLOW_PATH, github_operation="create",
            github_compute="github", github_environment_id=job.environment.id,
            github_environment_revision=job.environment.updated_at)
        case.inputs.update(created=trial.created, observed=prior, state=trial.state, plan=trial.plan,
                           inspect_saved=lambda _: trial.plan)
        fixture.data["observation"] = digest(prior)
        fixture.encode()
        fixture.responses["actions/runs/" + run] = dict(fixture.responses["actions/runs/" + str(job.run)],
            id=int(run), head_sha=original.dispatch.source, status="completed", conclusion="success")
        self.use_fixture()
        self.scope = replace(self.scope, review=replace(self.scope.review,
            reviewed_sha256=digest(dict(fixture.data, source=job.source))))
        return original, run, receipt

    def test_no_prior_reads_before_review_and_observation(self):
        _, run, _ = self.removal_fixture()
        valid = self.scope
        changed = dict(valid.inputs, observed=dict(valid.inputs["observed"], run=str(int(run) + 9)))
        stale = replace(valid.review, reviewed_sha256="0"*64)
        with patch.object(type(valid.inputs["journal"]), "samefile") as samefile, \
                patch.object(mod.issuer, "_creation") as creation, \
                patch.object(mod.removal, "_inspected") as inspected:
            for name, scope in (("stale review", replace(valid, review=stale)),
                                ("altered prior run", replace(valid, inputs=changed))):
                with self.subTest(case=name):
                    self.scope = scope
                    with self.assertRaises(RuntimeError):
                        mod.read("1"*64)
                    samefile.assert_not_called()
                    creation.assert_not_called()
                    inspected.assert_not_called()

    def test_exact_removal_after_retirement(self):
        original, run, receipt = self.removal_fixture()
        case = self.fixture.case
        fixture, prior, plan = case.fixture, case.inputs["observed"], case.inputs["plan"]
        with patch.object(mod.issuer, "_creation", wraps=mod.issuer._creation) as creation:
            result = self.project()
            self.assertEqual(creation.call_count, 2)
        self.assertEqual(result["previous"], dict(run=run, source=original.dispatch.source, receipt=receipt))
        self.assertEqual(result["terms"]["removal"]["observed"], digest(prior))
        case.inputs["inspect_saved"] = lambda _: {}
        with self.assertRaises(Exception):
            mod.read("2"*64)
        case.inputs["inspect_saved"] = lambda _: plan
        (fixture.journal / ("uncertain-" + run)).touch()
        with self.assertRaises(Exception):
            mod.read("3"*64)


if __name__ == "__main__":
    unittest.main()
