"""Synthetic, authenticated-reader contract tests only."""
from base64 import b64encode
from copy import deepcopy
from contextlib import nullcontext
from unittest.mock import Mock, patch
from uuid import uuid4
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace
import unittest

import github_writer_dispatch as gh
from install_service import record, release_digest
import release_snapshot as rs
import pilot_engine as engine
from supervised_install import canonical, digest
import writer_release


class Sequence(unittest.TestCase):
    def setUp(self):
        self.journal = Path(self.enterContext(TemporaryDirectory()))
        self.api = SimpleNamespace(get=lambda path: deepcopy(self.responses[path]))
        self.previous_verified = lambda prior: prior == self.expected
        self.installed = {"qualification": "a" * 64}
        self.observed = dict(run="101", provider_id=220, effect="pilot", retired=True)
        self.database = "d" * 64
        self.begin("create")

    def begin(self, operation):
        removal = operation == "remove"
        src = ("2" if removal else "1") * 40
        plan = ("b" if removal else "c") * 64
        terms = gh.WriterInputs(rs.PILOT, plan, operation, "github")
        repo = dict(id=gh.REPOSITORY_ID, owner=dict(id=gh.OWNER_ID), full_name=gh.REPOSITORY)
        deploy = 21 if removal else 20
        start = int(time.time()) - 5
        self.data = dict(delegation=digest(self.installed), operation=operation, plan=plan,
                         qualification=self.installed["qualification"], deploy=deploy, start=start,
                         end=start + 600, database=self.database if removal else None,
                         observation=digest(self.observed) if removal else None)
        self.file = dict(path=rs.PATH, type="file", sha="e"*40, encoding="base64")
        self.encode()
        self.responses = {
            "branches/main": dict(name="main", protected=True, commit=dict(sha=src)),
            "commits/main": dict(sha=src),
            "pulls/1": dict(number=1, merged=True, merge_commit_sha=src, base=dict(ref="main", repo=repo),
                            head=dict(repo=repo), changed_files=1),
            "pulls/1/files": [dict(filename=rs.PATH, sha=self.file["sha"], status="modified")],
            "actions/runs/2": dict(id=2, head_sha=src, head_branch="main", path=rs.CI, event="push",
                                   repository=repo, head_repository=repo, name="CI",
                                   status="completed", conclusion="success"),
            f"contents/{rs.PATH}?ref={src}": self.file,
        }
        self.args = (src, self.installed, terms, deploy, 1, 2, digest(dict(self.data, source=src)))

    def encode(self):
        raw = canonical(self.data) + b"\n"
        self.file.update(size=len(raw), content=b64encode(raw).decode())

    def test_two_under_one_install(self):
        pin = release_digest()
        first = rs.reserve(self, *self.args)
        with self.assertRaises(FileExistsError):
            rs.reserve(self, *self.args)
        self.expected = dict(order=dict(source=first.source, delegation=first.delegation,
                                        inputs=vars(self.args[2])), plan=first.plan,
                             run="101", provider_id=220, effect="pilot")
        self.begin("remove")
        with self.assertRaises(FileNotFoundError):
            rs.reserve(self, *self.args, observed=self.observed, database=self.database)
        record(self.journal, "complete-create", self.expected)
        with self.assertRaises(RuntimeError):
            rs.reserve(self, *self.args, observed=dict(self.observed, run="102"), database=self.database)
        second = rs.reserve(self, *self.args, observed=self.observed, database=self.database)
        with self.assertRaises(FileExistsError):
            rs.reserve(self, *self.args, observed=self.observed, database=self.database)
        self.assertEqual(first.delegation, second.delegation)
        self.assertNotEqual(first.source, second.source)
        self.assertNotEqual(first.plan, second.plan)
        self.assertEqual(pin, release_digest())
        self.assertEqual(writer_release.RELEASES, ())
        with self.assertRaises(RuntimeError):
            first.check(*self.args[:4], time.time())

    def test_retirement_lost(self):
        self.test_engine_two_dispatches_same_install(lost=True)

    def test_engine_two_dispatches_same_install(self, lost=False):
        pause = str(uuid4())
        self.approved = self.consume = self.finish = self.window_verified = self.authenticated = lambda *args: True
        self.await_pending = self.await_retirement = lambda *args: None
        self.window = lambda *args: ({}, "approved")
        self.credential_context = lambda key: "c" * 64 if key["generation"] == 1 else "d" * 64
        self.exclusive = Mock(side_effect=lambda *args: nullcontext(SimpleNamespace(
            identity="a"*64, generation=self.generation, pause_id=pause, check=lambda: True)))
        self.api.post = Mock()
        created = dict(plan_sha256=self.args[2].plan_sha256)
        self.reviewed_release = lambda scope: rs.Review(scope, *self.args[3:], self.data["database"])

        def send(api, source, **inputs):
            terms = self.args[2]
            with self.assertRaises(ValueError):
                rs.current("f" * 40)
            with self.assertRaises(ValueError):
                rs.current(source, dispatch=SimpleNamespace(source=source))
            with self.assertRaises(ValueError):
                rs.current(source, api=object())
            rs.current(source).check(rs.PILOT, terms.plan_sha256, terms.operation, "github", time.time())
            api.post(gh.DISPATCH_PATH, terms.dispatch_body())
            return gh.Dispatch(100 + self.generation, source, terms, gh.ProtectedEnvironment(1, "2026-01-01T00:00:00Z"))

        import cloud_listener
        workers = Mock()
        if lost:
            workers.await_retirement.side_effect = TimeoutError
        check = Mock()
        self.enterContext(patch.object(cloud_listener, "preflight", side_effect=lambda *a: nullcontext(check)))
        def lifecycle(service, key, job, row, admission):
            self.assertIs(admission, check)
            self.assertEqual(check.call_count, 2 * self.generation)
            self.assertIs(service, self)
            self.assertEqual(row["run"], str(job.run))
            self.assertEqual(key["generation"], self.generation)
            return nullcontext(workers)
        self.enterContext(patch.object(cloud_listener, "lifecycle", lifecycle))

        def stage(job, *args, **kwargs):
            self.assertIs(rs.current(job.source, dispatch=job).job, job)
            row = dict(run=str(job.run))
            args[5]({}, row)
            for prefix in ("reserved-", "watching-", "staged-", "retired-"):
                record(self.journal, prefix + row["run"], row)
            return row

        def proof(key, job):
            operation = job.inputs.operation
            intent = engine.read(self.journal, "intent-" + operation)
            return dict(key=key, run=str(job.run), receipt=digest(dict(run=str(job.run))),
                        order=intent["order"], provider_id=220, credentials=self.credential_context(key),
                        created=digest(created), channels=sorted(["github", "issuer", *engine.SERVICES]),
                        gateway_used=False, independent_cleanup=True, all_signed_out=True, cumulative_audit=True,
                        provider_credentials_revoked=True, pending=[], uncertain=[],
                        provider_present=operation == "create", state_verified=True, success=True, effect="pilot")

        self.observation = proof
        self.enterContext(patch.object(engine, "dispatch_create", send))
        self.enterContext(patch.object(engine, "dispatch_remove", send))
        self.enterContext(patch.object(engine, "stage", stage))
        inputs = dict(manifest=dict(effect="pilot", deploy=20), receipt=created,
                      settings=dict(runtime_sha=self.args[0], deploy=20))

        def run():
            source, installed, terms = self.args[:3]
            return engine.dispatch_reviewed(self, installed, source, terms.operation, terms.plan_sha256, inputs, "ok")

        with self.assertRaises(RuntimeError):
            run()
        self.exclusive.assert_not_called()
        self.enterContext(patch.object(writer_release, "DELEGATION_SHA256", digest(self.installed)))
        self.enterContext(patch.object(writer_release, "ISSUER_QUALIFICATION", self.installed["qualification"]))
        for self.generation in (1, 2):
            if self.generation == 2:
                self.expected = engine.read(self.journal, "complete-create")
                self.begin("remove")
                inputs = dict(created=created, observed=self.observed, saved=b"", state={}, inspect_saved=None)
            if lost:
                with self.assertRaises(TimeoutError):
                    run()
                self.assertTrue((self.journal/"reconcile-101").is_file())
                self.assertTrue((self.journal/"retirement-intent-101").is_file())
                self.assertFalse((self.journal/"retirement-confirmed-101").exists())
                self.assertFalse((self.journal/"complete-create").exists())
                return
            self.assertTrue(run().endswith("/" + str(100 + self.generation)))
            self.assertIs(rs.current(self.args[0]), writer_release)
            with self.assertRaises(FileExistsError):
                run()
            self.assertEqual(self.exclusive.call_count, self.generation)
            self.assertEqual(self.api.post.call_count, self.generation)
            dispatch = engine.read(self.journal, "dispatch-" + self.args[2].operation)
            self.assertEqual(dispatch["environment"]["id"], 1)
            self.assertEqual(dispatch["review"], digest(vars(self.reviewed_release(dispatch["key"]["scope"]))))
            self.assertEqual(engine.read(self.journal, "release-" + self.args[2].operation)["release"], self.args[-1])

    def test_engine_review_lost_after_consumption(self):
        self.enterContext(patch.object(writer_release, "DELEGATION_SHA256", digest(self.installed)))
        self.enterContext(patch.object(writer_release, "ISSUER_QUALIFICATION", self.installed["qualification"]))
        self.approved = lambda *args: True
        self.exclusive = lambda *args: nullcontext(SimpleNamespace(
            identity="a"*64, generation=1, pause_id=str(uuid4()), check=lambda: True))
        self.reviewed_release = lambda scope: rs.Review(scope, *self.args[3:], None)
        self.api.post = Mock()

        def consume(*args):
            self.reviewed_release = lambda scope: None
            return True

        self.consume = consume
        terms = self.args[2]
        inputs = dict(manifest=dict(deploy=20), receipt={}, settings=dict(runtime_sha=self.args[0], deploy=20))
        import cloud_listener
        with patch.object(cloud_listener, "INSTALLATION", None), patch.object(engine, "dispatch_create",
                          lambda api, source, **kw: api.post(gh.DISPATCH_PATH, terms.dispatch_body())):
            with self.assertRaises(RuntimeError):
                engine.dispatch_reviewed(self, self.installed, self.args[0], "create", terms.plan_sha256, inputs, "ok")
        self.assertFalse(list(self.journal.iterdir()))
        self.api.post.assert_not_called()
        self.assertIsNotNone(self.reviewed_release("unused"))
        with patch.object(cloud_listener, "preflight", return_value=nullcontext(Mock())), patch.object(engine, "dispatch_create",
                          lambda api, source, **kw: api.post(gh.DISPATCH_PATH, terms.dispatch_body())):
            with self.assertRaises(RuntimeError):
                engine.dispatch_reviewed(self, self.installed, self.args[0], "create", terms.plan_sha256, inputs, "ok")
        self.assertTrue((self.journal / "intent-create").exists())
        self.api.post.assert_not_called()
        self.assertIs(rs.current(self.args[0]), writer_release)

    def test_missing_review(self):
        with self.assertRaises(RuntimeError):
            rs.reserve(self, *self.args[:-1], "0"*64)
        self.assertFalse(list(self.journal.iterdir()))

    def test_unreviewed_and_drift(self):
        for path, key, value in (("branches/main", "protected", False), ("commits/main", "sha", "f"*40),
                                 ("pulls/1", "merged", False), ("pulls/1", "changed_files", 2),
                                 ("actions/runs/2", "conclusion", "failure"), ("actions/runs/2", "event", "pull_request")):
            self.begin("create")
            self.responses[path][key] = value
            with self.assertRaises(RuntimeError):
                rs.reserve(self, *self.args)
        self.assertFalse(list(self.journal.iterdir()))

    def test_wrong_bindings(self):
        for key, value in (("plan", "0"*64), ("qualification", "0"*64), ("operation", "remove"),
                           ("start", 0), ("deploy", True), ("delegation", "0"*64), ("database", self.database)):
            self.begin("create")
            self.data[key] = value
            self.encode()
            self.args = (*self.args[:-1], digest(dict(self.data, source=self.args[0])))
            with self.assertRaises((RuntimeError, ValueError)):
                rs.reserve(self, *self.args)
        self.assertFalse(list(self.journal.iterdir()))


if __name__ == "__main__":
    unittest.main()
